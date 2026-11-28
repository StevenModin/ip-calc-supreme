"""会话内集合变量、严格集合表达式和 CSV 导出；由 ip_calc 交互命令调用。"""

import csv
import hashlib
import ipaddress
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from . import batch


def expression_tokens(expression: str, variables):
    """解析完整变量名及旧式紧凑并集，供运算和导出命名共用。"""
    for match in re.finditer(rf"{batch.SET_NAME_PATTERN}|\s+|.", expression):
        token = match.group()
        # 自定义名可以包含 v；优先匹配完整名称，再兼容旧的 AvB 写法。
        if token not in variables and "v" in token and re.fullmatch(r"[A-Z]+(?:v[A-Z]+)*v?", token):
            for part in re.finditer(r"[A-Z]+|v", token):
                yield part.group(), match.start() + part.start()
        elif not token.isspace():
            yield token, match.start()


def evaluate(
    expression: str, variables: dict[str, tuple[batch.Interval, ...]]
) -> list[batch.Interval]:
    """用双栈解析表达式，避免执行 Python 代码或因深层括号触发递归上限。"""
    values: list[list[batch.Interval]] = []
    operators: list[str] = []
    priority = {"v": 1, "-": 2, "^": 3}

    def apply() -> None:
        right, left = values.pop(), values.pop()
        operator = operators.pop()
        if operator == "v":
            result = batch.merge(left + right)
        elif operator == "-":
            # 表达式差集严格保留方向，不使用 diff 命令的自动反转规则。
            result = batch.subtract(left, right)
        else:
            result = batch.subtract(left, batch.subtract(left, right))
        values.append(result)

    expect_value = True
    for token, position in expression_tokens(expression, variables):
        location = f"第 {position + 1} 列"
        if expect_value:
            if token == "(":
                operators.append(token)
            elif re.fullmatch(batch.SET_NAME_PATTERN, token):
                if token not in variables:
                    raise ValueError(f"{location}：未定义集合 {token}")
                values.append(list(variables[token]))
                expect_value = False
            else:
                raise ValueError(f"{location}：需要集合名或左括号")
        elif token in priority:
            while operators and operators[-1] != "(" and priority[operators[-1]] >= priority[token]:
                apply()
            operators.append(token)
            expect_value = True
        elif token == ")":
            while operators and operators[-1] != "(":
                apply()
            if not operators:
                raise ValueError(f"{location}：右括号没有对应的左括号")
            operators.pop()
        else:
            raise ValueError(f"{location}：需要 v、^、- 或右括号")
    if expect_value:
        raise ValueError("表达式为空或缺少运算对象")
    while operators:
        if operators[-1] == "(":
            raise ValueError("左括号没有对应的右括号")
        apply()
    return values[0]


def expression_stem(expression: str, variables=None) -> str:
    parts = []
    expect_value = True
    for token, _ in expression_tokens(expression, variables or {}):
        # v 也可以是变量名；仅在两个运算对象之间作为并集运算符显示。
        parts.append("_v_" if token == "v" and not expect_value else token)
        expect_value = token == "(" or (not expect_value and token in ("v", "^", "-"))
    compact = "".join(parts)
    # 合法语法仅含 Windows 文件名可用字符；限制长度，为时间戳和路径保留空间。
    if len(compact) > 120:
        digest = hashlib.sha256(compact.encode()).hexdigest()[:12]
        return compact[:100] + "_" + digest
    return compact


def summary(name: str, intervals: tuple[batch.Interval, ...] | list[batch.Interval]) -> str:
    counts = []
    for version in (4, 6):
        count = sum(i.end - i.start + 1 for i in intervals if i.version == version)
        counts.append(f"IPv{version} 地址数 {batch.calc.quantity_expression(count, version)}")
    return f"{name}：{len(intervals)} 个区间；" + "；".join(counts)


def read_csv_set(path: Path) -> list[batch.Interval]:
    """恢复导出表中的精确区间；覆盖 CIDR 可能扩大范围，不能用作导入依据。"""
    intervals = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if not {"起始IP", "终止IP"}.issubset(reader.fieldnames or ()):
            raise ValueError("CSV 缺少起始IP、终止IP列，请使用程序导出的 CSV 文件")
        for row in reader:
            location = f"第 {reader.line_num} 行"
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"{location}：CSV 列数与表头不一致")
            start_text = row["起始IP"].strip()
            end_text = row["终止IP"].strip()
            # 导出表的汇总和输入警告只有说明，不表示地址结果。
            if (
                not start_text
                and not end_text
                and not any(row.get(field, "").strip() for field in batch.FIELDS if field != "说明")
            ):
                continue
            try:
                start = ipaddress.ip_address(start_text)
                end = ipaddress.ip_address(end_text)
                if start.version != end.version or int(start) > int(end):
                    raise ValueError("起止 IP 必须属于同一地址族，且起始 IP 不大于终止 IP")
            except ValueError as exc:
                raise ValueError(f"{location}：{exc}") from exc
            intervals.append(batch.Interval(start.version, int(start), int(end)))
    return batch.merge(intervals)


class SetSession:
    def __init__(self) -> None:
        # 不可变快照使 E=A 的结果不受 A 之后重新赋值、删除影响。
        self.variables: dict[str, tuple[batch.Interval, ...]] = {}

    def define(self, arguments: str) -> None:
        match = re.fullmatch(
            rf"({batch.SET_NAME_PATTERN})(?:\s*(=.*)|\s+(.+))?", arguments, re.DOTALL
        )
        if not match:
            raise ValueError(
                "用法：let 名称 [TXT或CSV路径]，或 let 名称 = 表达式；"
                "名称以字母、中文或下划线开头，后续可含数字"
            )
        name, assignment, path_text = match.groups()
        if assignment is not None:
            intervals = evaluate(assignment[1:], self.variables)
        else:
            intervals = self.read_set(name, path_text)
            if intervals is None:
                return
        # 完整解析成功后才提交，编辑取消、错误及中断均保留旧变量。
        self.variables[name] = tuple(intervals)
        print("已定义 " + summary(name, intervals))

    def read_set(self, name: str, path_text: str | None) -> list[batch.Interval] | None:
        with tempfile.TemporaryDirectory(prefix="ip-calc-set-") as temp:
            path = (
                Path(path_text.strip().strip('"'))
                if path_text
                else Path(temp) / f"ip_calc_{uuid4().hex}.txt"
            )
            if not path_text:
                path.write_text(
                    f"# 集合 {name}：每行一个 IP、CIDR、掩码或范围；# 后为注释。\n"
                    "# 空文件定义空集合；所有地址必须有效才会保存变量。\n",
                    encoding="utf-8-sig",
                )
                batch.open_editor(path)
                if batch.ask("保存后回车读取，[c] cancel 取消: ").strip().lower() in (
                    "c",
                    "cancel",
                ):
                    return None
            while True:
                try:
                    if path.suffix.lower() == ".csv":
                        return read_csv_set(path)
                    entries, warnings = batch.parse_document(
                        path.read_text(encoding="utf-8-sig"), "union"
                    )
                    if warnings:
                        raise ValueError(
                            "\n".join(
                                f"第 {w['行号']} 行：{w['原因']}；原始输入：{w['原始输入']}"
                                for w in warnings
                            )
                        )
                    return batch.merge([entry.interval for entry in entries])
                except (ValueError, OSError, csv.Error) as exc:
                    print(f"集合导入失败：{exc}")
                    if batch.ask(
                        "[e] edit 修正 / [c] cancel 取消（默认取消）: "
                    ).strip().lower() not in ("e", "edit"):
                        return None
                    batch.open_editor(path)
                    if batch.ask("保存后回车读取，[c] cancel 取消: ").strip().lower() in (
                        "c",
                        "cancel",
                    ):
                        return None

    def run(self, command: str, arguments: str) -> None:
        if command == "let":
            self.define(arguments)
        elif command == "calc":
            intervals = evaluate(arguments, self.variables)
            if not intervals:
                print("结果为空集")
                return
            stamp = datetime.now(UTC).astimezone().strftime("%Y%m%d_%H%M%S")
            output = Path.cwd() / f"{expression_stem(arguments, self.variables)}_{stamp}.csv"
            rows = [batch.result_row(item) for item in intervals]
            rows.append({"说明": f"汇总：\n表达式：{arguments}\n{summary('结果', intervals)}"})
            with output.open("x", encoding="utf-8-sig", newline="") as stream:
                batch.write_csv_stream(stream, batch.FIELDS, rows)
            print(summary("结果", intervals))
            print(f"结果表格：{output.resolve()}")
        elif command == "vars":
            if arguments:
                raise ValueError("用法：vars")
            print(
                "\n".join(summary(name, self.variables[name]) for name in sorted(self.variables))
                or "尚未定义集合变量"
            )
        else:
            if not re.fullmatch(batch.SET_NAME_PATTERN, arguments):
                raise ValueError(f"用法：{command} 集合名")
            if arguments not in self.variables:
                raise ValueError(f"未定义集合 {arguments}")
            if command == "del":
                del self.variables[arguments]
                print(f"已删除集合 {arguments}")
            else:
                intervals = self.variables[arguments]
                print(summary(arguments, intervals))
                for item in intervals:
                    covering = item.covering()
                    exact = (
                        int(covering.network_address) == item.start
                        and int(covering.broadcast_address) == item.end
                    )
                    print(
                        str(covering)
                        if exact
                        else f"{item.address(item.start)}-{item.address(item.end)}"
                    )
