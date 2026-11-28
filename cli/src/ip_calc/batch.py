"""批处理输入、区间集合运算和 CSV 导出；由 query/union/intersect/diff 命令调用。"""

import csv
import ipaddress
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import (
    Completer,
    Completion,
    NestedCompleter,
    PathCompleter,
)

from . import calc

OPERATIONS = ("query", "union", "intersect", "diff")
# 集合变量与表达式、路径补全共享名称规则，支持中文及其他 Unicode 字母。
SET_NAME_PATTERN = r"[^\W\d]\w*"
FIELDS = (
    "地址族",
    "CIDR",
    "IP地址段",
    "起始IP",
    "终止IP",
    "网络地址",
    "约定网关",
    "广播地址",
    "可用数",
    "总数",
    "掩码",
    "反掩码",
    "最小可覆盖它的CIDR网段",
    "包含的CIDR网段",
    "说明",
)


class CommandCompleter(Completer):
    def __init__(self, variables: Mapping[str, object] | None = None) -> None:
        self.variables = variables if variables is not None else {}

    def get_completions(self, document, complete_event):
        text = document.text_before_cursor
        parts = text.split(maxsplit=2)
        command = parts[0].lower() if parts else ""
        definition_path = re.fullmatch(rf"(?i:let)\s+{SET_NAME_PATTERN}\s+(.*)", text)
        if definition_path and not definition_path[1].startswith("="):
            from prompt_toolkit.document import Document

            path = definition_path[1]
            quoted = path.startswith('"')
            closed = quoted and len(path) > 1 and path.endswith('"')
            if quoted:
                path = path[1:-1] if closed else path[1:]
            # 空路径沿用当前工作目录，与 let 的相对路径及 CSV 导出位置一致。
            completer = PathCompleter(
                file_filter=lambda name: (
                    Path(name).is_dir() or Path(name).suffix.lower() in (".txt", ".csv")
                )
            )
            for completion in completer.get_completions(Document(path), complete_event):
                if closed:
                    yield Completion(
                        completion.text + '"',
                        start_position=completion.start_position - 1,
                        display=completion.display,
                    )
                else:
                    yield completion
            return
        if (command in ("calc", "show", "del") and " " in text) or (
            command == "let" and "=" in text
        ):
            word = document.get_word_before_cursor(pattern=re.compile(r"\w+"))
            # 兼容旧的 AvB 紧凑表达式；完整自定义名称始终优先。
            if word not in self.variables and re.fullmatch(r"[A-Z]+(?:v[A-Z]+)+", word):
                word = word.rsplit("v", 1)[1]
            for name in sorted(self.variables):
                if name.startswith(word):
                    yield Completion(name, start_position=-len(word))
            return
        # 操作名后的全部内容是路径，不能按空格继续拆分文件名。
        operation_path = re.fullmatch(r"(?i:query|union|intersect|diff)\s+(.*)", text)
        if operation_path:
            from prompt_toolkit.document import Document

            path = operation_path[1]
            yield from PathCompleter().get_completions(Document(path), complete_event)
        else:
            yield from NestedCompleter.from_nested_dict(
                {
                    **dict.fromkeys(OPERATIONS),
                    "let": None,
                    "calc": None,
                    "vars": None,
                    "show": None,
                    "del": None,
                    "mode": {"4": {"dec", "bin", "hex"}, "6": {"hex", "bin", "full"}},
                    "help": None,
                    "clear": None,
                    "quit": None,
                }
            ).get_completions(document, complete_event)


def create_session(
    variables: Mapping[str, object] | None = None,
) -> PromptSession[str] | None:
    if os.name == "nt":
        from prompt_toolkit.output.win32 import NoConsoleScreenBufferError

        try:
            return PromptSession(completer=CommandCompleter(variables), complete_while_typing=False)
        except NoConsoleScreenBufferError:
            # 部分宿主宣称是 TTY，却没有 Windows 控制台缓冲区。
            return None
    return PromptSession(completer=CommandCompleter(variables), complete_while_typing=False)


@dataclass(frozen=True, order=True)
class Interval:
    version: int
    start: int
    end: int

    def address(self, value: int):
        return (ipaddress.IPv4Address if self.version == 4 else ipaddress.IPv6Address)(value)

    def cidrs(self):
        return ipaddress.summarize_address_range(self.address(self.start), self.address(self.end))

    def covering(self):
        bits = 32 if self.version == 4 else 128
        cls = ipaddress.IPv4Network if self.version == 4 else ipaddress.IPv6Network
        return cls((self.start, bits - (self.start ^ self.end).bit_length()), strict=False)


@dataclass(frozen=True)
class Entry:
    group: str
    line: int
    raw: str
    interval: Interval


def template(operation: str) -> str:
    text = (
        f"# 批量操作：{operation}。每行一个 IP、CIDR、掩码或范围。\n"
        "# # 后为注释；示例：10.1.1.0/24\n"
        "# 保存后回控制台按回车读取；[c] cancel 取消。\n"
    )
    if operation == "intersect":
        text += "# 至少两个集合，可新增 [C]、[D]…[Z]、[AA] 等分区，无固定数量上限。\n# 分区名称为大写英文字母，可不连续；名称不可重复，每个集合须有有效输入。\n"
    elif operation == "diff":
        text += "# 仅支持 [A]、[B]。默认 A-B；A 为 B 的非空真子集时自动改为 B-A。\n"
    if operation in ("diff", "intersect"):
        text += "\n[A]\n# 集合 A\n\n[B]\n# 集合 B\n"
    return text


def parse_document(text: str, operation: str) -> tuple[list[Entry], list[dict[str, str]]]:
    dual = operation in ("diff", "intersect")
    group = "" if dual else "A"
    seen: set[str] = set()
    entries: list[Entry] = []
    warnings: list[dict[str, str]] = []
    for line, raw in enumerate(text.splitlines(), 1):
        content = raw.partition("#")[0].strip()
        if not content:
            continue
        if content.startswith("[") and operation != "query":
            valid = (
                bool(re.fullmatch(r"\[[A-Z]+\]", content))
                if operation == "intersect"
                else content in ("[A]", "[B]")
            )
            if not dual or not valid or content in seen:
                raise ValueError(f"第 {line} 行：未知或重复分区 {content}")
            seen.add(content)
            group = content[1:-1]
            continue
        if not group:
            raise ValueError(f"第 {line} 行：地址位于分区之外")
        try:
            parsed = calc.parse_query(content)
            if isinstance(parsed, calc.ParsedRange):
                start, end = parsed.start, parsed.end
            else:
                start, end = (
                    parsed.network.network_address,
                    parsed.network.broadcast_address,
                )
            entries.append(Entry(group, line, raw, Interval(start.version, int(start), int(end))))
        except ValueError as exc:
            warnings.append({"集合": group, "行号": str(line), "原始输入": raw, "原因": str(exc)})
    if operation == "diff" and seen != {"[A]", "[B]"}:
        raise ValueError("文件必须包含且仅包含一个 [A] 和一个 [B] 分区")
    if operation == "intersect":
        if len(seen) < 2:
            raise ValueError("交集至少需要两个集合分区")
        valid_groups = {entry.group for entry in entries}
        empty = sorted(section for section in seen if section[1:-1] not in valid_groups)
        if empty:
            raise ValueError(f"集合 {', '.join(empty)} 不能为空或全部解析失败")
    return entries, warnings


def merge(intervals: list[Interval]) -> list[Interval]:
    result: list[Interval] = []
    for item in sorted(intervals):
        if result and result[-1].version == item.version and item.start <= result[-1].end + 1:
            prev = result[-1]
            result[-1] = Interval(prev.version, prev.start, max(prev.end, item.end))
        else:
            result.append(item)
    return result


def subtract(a: list[Interval], b: list[Interval]) -> list[Interval]:
    """对已合并区间使用单调游标扣除，复杂度由条目数决定，不由 IP 数量决定。"""
    result: list[Interval] = []
    j = 0
    for item in a:
        cursor = item.start
        while j < len(b) and (
            b[j].version < item.version or (b[j].version == item.version and b[j].end < cursor)
        ):
            j += 1
        k = j
        while k < len(b) and b[k].version == item.version and b[k].start <= item.end:
            other = b[k]
            if other.start > cursor:
                result.append(Interval(item.version, cursor, other.start - 1))
            cursor = max(cursor, other.end + 1)
            if cursor > item.end:
                break
            k += 1
        j = k
        if cursor <= item.end:
            result.append(Interval(item.version, cursor, item.end))
    return result


def calculate(entries: list[Entry], operation: str) -> tuple[list[Interval], str]:
    # 查询逐条处理，不经过集合归一化；即使全部无效，也应导出对应错误行。
    if operation == "query":
        return [entry.interval for entry in entries], "query"
    if operation not in OPERATIONS:
        raise ValueError("未知操作，请使用 query/union/intersect/diff")
    if operation == "intersect":
        groups: dict[str, list[Interval]] = {}
        for entry in entries:
            groups.setdefault(entry.group, []).append(entry.interval)
        if len(groups) < 2:
            raise ValueError("交集至少需要两个有有效输入的集合")
        result = merge(next(iter(groups.values())))
        # 文档已完整校验，交集变空后才可安全提前结束，不漏检后续空分区。
        for intervals in list(groups.values())[1:]:
            if not result:
                break
            other = merge(intervals)
            result = subtract(result, subtract(result, other))
        return result, " ∩ ".join(groups)
    a = merge([entry.interval for entry in entries if entry.group == "A"])
    b = merge([entry.interval for entry in entries if entry.group == "B"])
    if operation in ("intersect", "diff") and (not a or not b):
        raise ValueError("A、B 均须有有效输入，不能为空或全部解析失败")
    if not a:
        raise ValueError("未输入有效地址，或全部解析失败")
    if operation == "union":
        return merge(a + b), "并集"
    if operation == "diff":
        remaining = subtract(a, b)
        # 只纠正非空真子集；相等集合的合法结果为空，不应反转。
        if not remaining and a != b:
            return subtract(b, a), "B - A"
        return remaining, "A - B"
    raise ValueError("未知集合运算")


def result_row(item: Interval) -> dict[str, str]:
    covering = item.covering()
    exact = (
        int(covering.network_address) == item.start and int(covering.broadcast_address) == item.end
    )
    count = item.end - item.start + 1
    cidr = str(covering) if exact else ""
    row = dict.fromkeys(FIELDS, "")
    row.update(
        {
            "地址族": f"IPv{item.version}",
            "起始IP": str(item.address(item.start)),
            "终止IP": str(item.address(item.end)),
            "总数": calc.quantity_expression(count, 6) if item.version == 6 else str(count),
            "CIDR": cidr,
            "最小可覆盖它的CIDR网段": "" if exact else str(covering),
            "包含的CIDR网段": "" if exact else "\n".join(str(cidr) for cidr in item.cidrs()),
            "IP地址段": str(item.address(item.start))
            if item.start == item.end
            else f"{item.address(item.start)}-{item.address(item.end)}",
        }
    )
    if exact:
        usable = calc.usable_count(covering)
        row.update(
            {
                "网络地址": str(covering.network_address),
                "约定网关": str(calc.network_gateway(covering)),
                "可用数": calc.quantity_expression(usable, 6) if item.version == 6 else str(usable),
            }
        )
        if item.version == 4:
            row.update(
                {
                    "广播地址": str(covering.broadcast_address),
                    "掩码": str(covering.netmask),
                    "反掩码": str(covering.hostmask),
                }
            )
    return row


def write_csv_stream(stream, fields: tuple[str, ...], rows) -> None:
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        # 原文可含任意注释；阻止表格软件将导入内容当作公式执行。
        writer.writerow(
            {
                key: "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value
                for key, value in row.items()
            }
        )


def export(
    output: Path,
    entries: list[Entry],
    warnings: list[dict[str, str]],
    operation: str,
) -> str:
    intervals, actual = calculate(entries, operation)
    rows = []
    if operation == "query":
        # 有效与无效输入按原始行号重新交织，重复输入也各占一行。
        # 来源写入现有说明列，保持 CSV 列结构与集合运算一致。
        numbered_rows = []
        for entry in entries:
            row = result_row(entry.interval)
            row["说明"] = f"第 {entry.line} 行；原始输入：{entry.raw}"
            numbered_rows.append((entry.line, row))
        for warning in warnings:
            numbered_rows.append((int(warning["行号"]), {"说明": warning_text(warning)}))
        rows = [row for _, row in sorted(numbered_rows, key=lambda item: item[0])]
    else:
        rows = [result_row(item) for item in intervals]
    dual = operation in ("intersect", "diff")
    report = (
        f"请求运算：{operation}\n实际运算：{actual}\n"
        if dual
        else f"操作：{'并集' if operation == 'union' else '批量查询'}\n"
    )
    report += f"有效输入：{len(entries)}\n无效输入：{len(warnings)}\n结果条数：{len(intervals)}\n"
    if operation == "query":
        report += f"输出记录：{len(rows)}\n"
    if warnings:
        report += (
            "WARNING：无效输入已在原位置记录，未生成地址结果。\n"
            if operation == "query"
            else "WARNING：基于有效输入完成，结果可能不完整。\n"
        )
    if operation == "diff" and actual == "B - A":
        report += "WARNING：A 完全包含于 B，按减反自动纠正规则执行 B - A。\n"
    if operation != "query":
        rows.extend({"说明": warning_text(warning, dual)} for warning in warnings)
    rows.append({"说明": "汇总：\n" + report.rstrip()})
    with output.open("x", encoding="utf-8-sig", newline="") as stream:
        write_csv_stream(stream, FIELDS, rows)
    return report


def warning_text(warning: dict[str, str], include_group: bool = False) -> str:
    source = f"集合 {warning['集合']} " if include_group else ""
    return (
        f"WARNING：{source}第 {warning['行号']} 行："
        f"{warning['原因']}；原始输入：{warning['原始输入']}"
    )


def open_editor(path: Path) -> None:
    if os.name != "nt":
        raise OSError("默认编辑入口需要 Windows；请通过文件路径导入")
    subprocess.Popen(["notepad.exe", str(path)])


def ask(prompt: str) -> str:
    """交互光标跟随提示；重定向输入没有终端回显，需补充提交后的换行。"""
    answer = input(prompt.rstrip() + " ")
    if not sys.stdin.isatty():
        print()
    return answer


def run_batch(args: list[str]) -> None:
    if not args or args[0].lower() not in OPERATIONS:
        raise ValueError("用法：query/union/intersect/diff [TXT路径]")
    operation = args[0].lower()
    path_text = " ".join(args[1:]).strip().strip('"')
    if path_text.lower() in ("c", "cancel"):
        return
    with tempfile.TemporaryDirectory(prefix="ip-calc-") as temp:
        # 文件名也保持唯一，便于记事本区分批次；重新编辑仍沿用本批次的同一文件。
        path = (
            Path(path_text) if path_text else Path(temp) / f"ip_calc_{operation}_{uuid4().hex}.txt"
        )
        if not path_text:
            path.write_text(template(operation), encoding="utf-8-sig")
            open_editor(path)
            if ask("保存后回车读取，[c] cancel 取消: ").strip().lower() in (
                "c",
                "cancel",
            ):
                return
        while True:
            try:
                entries, warnings = parse_document(path.read_text(encoding="utf-8-sig"), operation)
                calculate(entries, operation)
            except ValueError as exc:
                print(f"输入错误：{exc}")
                if ask("[e] edit 重新编辑 / [c] cancel 取消（默认取消）: ").strip().lower() not in (
                    "e",
                    "edit",
                ):
                    return
                open_editor(path)
                if ask("保存后回车读取，[c] cancel 取消: ").strip().lower() in (
                    "c",
                    "cancel",
                ):
                    return
                continue
            counts = f"有效 {len(entries)} 行，无效 {len(warnings)} 行"
            if operation in ("intersect", "diff"):
                groups_count: dict[str, int] = {}
                for entry in entries:
                    groups_count[entry.group] = groups_count.get(entry.group, 0) + 1
                counts += "；" + "，".join(
                    f"{name} {count} 行" for name, count in groups_count.items()
                )
            print(counts)
            if warnings:
                for warning in warnings:
                    print(f"WARNING：第 {warning['行号']} 行 {warning['原因']}")
                default = "取消" if operation == "diff" else "continue"
                continuation = "保留错误记录并继续" if operation == "query" else "跳过错误继续"
                choice = (
                    ask(
                        f"[e] edit 修正 / [y] continue {continuation} / [c] cancel 取消（默认{default}）: "
                    )
                    .strip()
                    .lower()
                )
                if not choice and operation != "diff":
                    choice = "continue"
                if choice in ("e", "edit"):
                    open_editor(path)
                    if ask("保存后回车读取，[c] cancel 取消: ").strip().lower() in (
                        "c",
                        "cancel",
                    ):
                        return
                    continue
                if choice not in ("y", "continue"):
                    return
            break
        output = Path.cwd() / (
            f"{operation}_" + datetime.now(UTC).astimezone().strftime("%Y%m%d_%H%M%S") + ".csv"
        )
        print(export(output, entries, warnings, operation), end="")
        print(f"结果表格：{output.resolve()}")
