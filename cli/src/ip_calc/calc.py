"""IPv4/IPv6 单条与批量网络计算器；Python 3.14+，通过 uv 安装项目依赖。"""

import ipaddress
import os
import shutil
import subprocess
import sys
import unicodedata
from dataclasses import dataclass
from typing import Literal

IPv4Mode = Literal["dec", "bin", "hex"]
IPv6Mode = Literal["hex", "bin", "full"]
AddressMode = IPv4Mode | IPv6Mode

PANEL_WIDTH = 72

MODE_LABELS = {
    "dec": "点分十进制",
    "hex": "十六进制",
    "bin": "二进制",
    "full": "全展开十六进制",
}

HELP_TEXT = """
基础命令:
  直接输入地址即可查询，例如：
    10.1.1.1                       IPv4 单地址
    10.1.1.1/24                    IPv4 网段
    10.1.1.1 255.255.255.0         IPv4 地址 + 掩码
    10.1.1.1 0.0.0.255 inv         IPv4 地址 + 反掩码；inv 可简写为 i
    10.1.1.2-10.1.1.12             IPv4 范围，也可写 10.1.1.2-12
    2001:db8::1                    IPv6 单地址
    2001:db8::/32                  IPv6 网段
    2001:db8::1-2001:db8::ff       IPv6 范围
  范围包含首尾地址，起始地址不能大于结束地址；IPv6 范围使用完整端点。
  掩码和反掩码必须连续；IPv6 不支持 zone ID（如 %eth0）。

  help / h / ?      查看帮助
  clear / cls / c   清屏
  quit / exit / q   退出，也可按 Ctrl+C
  mode / m          选择显示格式；回车取消
  mode 4 hex        切换 IPv4：dec 十进制（默认）、bin 二进制、hex 十六进制
  mode 6 full       切换 IPv6：hex 标准格式（默认）、bin 二进制、full 完整格式
  切换格式后会重新显示上一条有效查询。

批处理命令:
  query             逐条查询，保留输入顺序和重复行；错误也在原位置输出
  union             并集：合并所有地址，自动去重
  intersect         交集：只保留各集合共有的地址
  diff              差集：从 A 中扣除 B
    若 A 完全包含于 B 且两者不相等，自动改算 B-A 并提示。

  命令后可加 TXT 路径，例如 union "D:/data/ip.txt"。
  不加路径则打开记事本；保存后回控制台按回车读取。
  查询、并集每行一个输入；交集、差集用同一文件中的 [A]、[B] 分区。
  交集可增加 [C]、[AA] 等分区；名称须为大写字母、不可重复，每组须有有效输入。
  支持空行和 # 注释；c/cancel 取消，报错后可用 e/edit 修正。
  query 忽略空行和纯注释行；每条输入对应一条记录，错误原因写在“说明”中。
  query 有错误时回车继续并保留错误记录；集合运算不要求与输入逐行对应。
  union/intersect 有错误时回车跳过；diff 须输入 y 或 continue 才继续。
  结果自动导出到当前目录：<操作>_<时间>.csv。

集合高级命令:
  let A                         打开记事本，输入并保存集合 A
  let B "D:/data/b.txt"         从 UTF-8 TXT 文件导入集合 B
  let C result.csv              从程序导出的 CSV 导入集合 C
    文件路径支持 Tab 补全，默认扫描当前工作目录的 TXT、CSV 和子目录。
  let E = A v (B ^ C) - D       计算并保存为 E；A、B、C、D 须先定义
    也可用 let F = E 复制集合。之后修改源集合，不影响已保存的结果。
    let 只保存变量，不导出文件；TXT 每行一个输入，不写 [A] 分区。
    空文件表示空集；有错误须修正或取消，失败时保留原变量。

  vars              列出所有变量及区间数、地址数量
  show A            查看集合 A 的内容
  del A             删除集合 A
  calc E            导出 E：E_<时间>.csv
  calc A v (B ^ C) - D
                    计算并导出：A_v_(B^C)-D_<时间>.csv

  集合名区分大小写，支持字母、中文、下划线及后续数字，如 office、办公网2。
  例如 let office result.csv；let 结果 = office v 办公网2。
  名称不能含空格或运算符；退出程序后变量清除。
  v 并集、^ 交集、- 差集；优先级为括号 > ^ > - > v，同级从左到右。
  自定义名称做并集时用空格分隔 v；兼容 AvB，已定义的完整名称优先。
  表达式中的 A-B 始终从 A 扣除 B，不自动交换方向。
  所有集合运算均包含网络地址和广播地址；IPv4、IPv6 分别计算，结果可以为空。
  calc 文件名去除表达式空白，并集运算符写为 _v_；同名文件不覆盖。
  calc 结果为空集时仅提示“结果为空集”，不导出文件。
  CSV 不受显示格式影响。

结果说明:
  最小可覆盖它的CIDR网段：覆盖整个输入范围的最小单个网段，可能包含输入以外的地址。
  包含的CIDR网段：恰好覆盖输入范围的最少网段，不多也不少，不穷举所有更小子网。
    例如 10.1.1.2-10.1.1.5：覆盖网段是 10.1.1.0/29；精确分解为
    10.1.1.2/31 和 10.1.1.4/31。集合运算始终使用原始范围。
  约定网关：网络地址加一；单地址时为自身，不代表实际设备配置。
  可用数：IPv4 通常排除网络、广播地址；IPv6 通常排除网段首地址，不额外扣除网关。
    IPv4 /31、/32 和 IPv6 /127、/128 的全部地址均计入可用数。
  IPv6 数量用 2^n 等精确表达式表示；CSV 的 IP地址段包含首尾地址。
""".strip()


ParsedNetwork = ipaddress.IPv4Interface | ipaddress.IPv6Interface


@dataclass(frozen=True)
class ParsedRange:
    start: ipaddress.IPv4Address | ipaddress.IPv6Address
    end: ipaddress.IPv4Address | ipaddress.IPv6Address
    covering_network: ipaddress.IPv4Network | ipaddress.IPv6Network
    contained_networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]

    @property
    def exact_match(self) -> bool:
        return (
            self.start == self.covering_network.network_address
            and self.end == self.covering_network.broadcast_address
        )


def parse_query(raw_text: str) -> ParsedNetwork | ParsedRange:
    if "%" in raw_text:
        raise ValueError("不支持带 zone ID 的 IPv6 地址")
    if "-" in raw_text:
        if ":" in raw_text:
            return parse_ipv6_range(raw_text)
        return parse_ipv4_range(raw_text)
    return parse_network(raw_text)


def parse_ipv6_range(raw_text: str) -> ParsedRange:
    if raw_text.count("-") != 1:
        raise ValueError("地址范围须使用一个连字符 -")
    left, right = (part.strip() for part in raw_text.split("-"))
    try:
        start, end = ipaddress.IPv6Address(left), ipaddress.IPv6Address(right)
    except ValueError as exc:
        raise ValueError(f"IPv6 范围两端必须为有效 IPv6 地址: {exc}") from exc
    if start > end:
        raise ValueError("起始地址不能大于结束地址")
    covering = ipaddress.IPv6Network(
        (int(start), 128 - (int(start) ^ int(end)).bit_length()), strict=False
    )
    return ParsedRange(start, end, covering, tuple(ipaddress.summarize_address_range(start, end)))


def parse_ipv4_range(raw_text: str) -> ParsedRange:
    if raw_text.count("-") != 1:
        raise ValueError("地址范围须使用一个连字符 - 分隔两个 IPv4 地址")
    start_text, end_text = (part.strip() for part in raw_text.split("-"))
    if not start_text or not end_text:
        raise ValueError("地址范围必须同时提供起始地址和结束地址")
    if ":" in start_text or ":" in end_text:
        raise ValueError("地址范围输入仅支持 IPv4")
    # 支持 IPv4 范围的末段简写，例如 10.1.1.2-20
    if end_text.isascii() and end_text.isdecimal():
        end_text = start_text.rsplit(".", 1)[0] + "." + end_text
    if any("/" in part or len(part.split()) != 1 for part in (start_text, end_text)):
        raise ValueError("地址范围两端只接受 IPv4 地址，不能附加 CIDR、掩码或其他参数")

    try:
        start = ipaddress.IPv4Address(start_text)
        end = ipaddress.IPv4Address(end_text)
    except ValueError as exc:
        raise ValueError(f"地址范围的 IPv4 地址无效: {exc}") from exc
    if start > end:
        raise ValueError("起始地址不能大于结束地址")

    # IPv4 转为 32 位整数后，异或结果的 1 表示两个端点在该位不同。
    # bit_length 给出最高不同位到最低位的位数；用 32 减去它，得到公共前缀长度。
    # CIDR 要同时包含首尾地址，最高不同位及后续位都必须留作主机位；
    # 使用最长公共前缀即可得到最小覆盖网段，但网段可能包含原范围之外的地址。
    # 两端相等时异或为 0，bit_length 为 0，因此正确得到单地址 /32。
    prefixlen = 32 - (int(start) ^ int(end)).bit_length()
    # start 未必是网段首地址；strict=False 会清零主机位，归一化为网络地址。
    covering = ipaddress.IPv4Network((int(start), prefixlen), strict=False)
    # 精确分解则从 start 起，每次取地址对齐且不超过 end 的最大 CIDR，再处理剩余范围。
    # 结果包含首尾、不重叠、不引入范围外地址；保留 /31、/32，不按可用主机数排除地址。
    # 标准库按网段边界推进，无须逐个枚举 IP；物化为 tuple 以保存生成器的全部结果。
    contained = tuple(network for network in ipaddress.summarize_address_range(start, end))
    return ParsedRange(start, end, covering, contained)


def clear_screen() -> None:
    if not sys.stdout.isatty():
        return
    command = ["cmd", "/c", "cls"] if os.name == "nt" else ["clear"]
    try:
        subprocess.run(command, check=False, stderr=subprocess.DEVNULL)
    except OSError:
        # 缺少清屏命令或终端能力时，保留计算入口。
        pass


def parse_network(raw_text: str) -> ParsedNetwork:
    text = raw_text.strip()
    if not text:
        raise ValueError("请输入 IP 地址或网段")

    parts = text.split()
    if len(parts) == 1:
        return parse_ip_or_cidr(parts[0])

    if len(parts) in (2, 3):
        return parse_ipv4_with_mask(parts)

    raise ValueError("输入格式过长，请输入 help 查看支持的格式")


def parse_ip_or_cidr(text: str) -> ParsedNetwork:
    if "/" in text:
        address_text, suffix = text.split("/", 1)
        if "." in suffix:
            # 点分掩码也执行严格验证，避免 CIDR 入口绕过普通掩码规则。
            return parse_ipv4_with_mask([address_text, suffix])
        return ipaddress.ip_interface(text)
    else:
        address = ipaddress.ip_address(text)
        return ipaddress.ip_interface(f"{address}/{address.max_prefixlen}")


def parse_ipv4_with_mask(parts: list[str]) -> ParsedNetwork:
    address_text, mask_text = parts[0], parts[1]
    inverse = len(parts) == 3 and parts[2].lower() in ("inv", "i")

    try:
        address = ipaddress.IPv4Address(address_text)
        mask = ipaddress.IPv4Address(mask_text)
    except ValueError as exc:
        raise ValueError(f"IPv4 地址或掩码无效: {exc}") from exc

    if len(parts) == 3 and not inverse:
        raise ValueError("第三段只支持 inv 或 i，用于表示反掩码")

    netmask = wildcard_to_netmask(mask) if inverse else mask
    host_bits = int(netmask) ^ 0xFFFFFFFF
    # 连续低位 1 的整数满足 x & (x + 1) == 0；0 和全 1 对应 /32、/0。
    # 用前缀构建，阻止 ipaddress 将写反的掩码自动解释为 hostmask。
    if host_bits & (host_bits + 1):
        hint = "反掩码" if inverse else "掩码"
        raise ValueError(f"IPv4 {hint}无效或方向写反: {mask_text}")
    return ipaddress.IPv4Interface((int(address), 32 - host_bits.bit_length()))


def wildcard_to_netmask(wildcard: ipaddress.IPv4Address) -> ipaddress.IPv4Address:
    return ipaddress.IPv4Address(int(wildcard) ^ 0xFFFFFFFF)


def format_address(
    address: ipaddress.IPv4Address | ipaddress.IPv6Address,
    mode: AddressMode,
) -> str:
    if isinstance(address, ipaddress.IPv4Address):
        return format_ipv4(address, mode)
    return format_ipv6(address, mode)


def format_ipv4(address: ipaddress.IPv4Address, mode: str) -> str:
    octets = str(address).split(".")
    if mode == "bin":
        return ".".join(f"{int(octet):08b}" for octet in octets)
    if mode == "hex":
        return ".".join(f"{int(octet):02X}" for octet in octets)
    return str(address)


def format_ipv6(address: ipaddress.IPv6Address, mode: str) -> str:
    if mode == "bin":
        value = f"{int(address):0128b}"
        return ":".join(value[index : index + 16] for index in range(0, 128, 16))
    if mode == "full":
        return address.exploded
    return str(address)


def format_count(count: int) -> str:
    return f"{count:,}"


def display_width(text: str) -> int:
    width = 0
    for char in text:
        width += 2 if unicodedata.east_asian_width(char) in ("F", "W") else 1
    return width


def pad_right(text: str, width: int) -> str:
    return text + " " * max(0, width - display_width(text))


def network_gateway(
    network: ipaddress.IPv4Network | ipaddress.IPv6Network,
) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    if network.num_addresses == 1:
        return network.network_address
    return network.network_address + 1


def format_address_range(
    start: ipaddress.IPv4Address | ipaddress.IPv6Address,
    end: ipaddress.IPv4Address | ipaddress.IPv6Address,
    mode: AddressMode,
) -> str:
    return f"{format_address(start, mode)}-{format_address(end, mode)}"


def usable_count(network: ipaddress.IPv4Network | ipaddress.IPv6Network) -> int:
    # 与 hosts() 的 /31、/32、/127、/128 特例一致，不遍历地址空间。
    if network.num_addresses <= 2:
        return network.num_addresses
    return network.num_addresses - (2 if network.version == 4 else 1)


def panel_width() -> int:
    return max(24, min(PANEL_WIDTH, shutil.get_terminal_size((PANEL_WIDTH, 24)).columns))


def wrap_line(text: str, width: int) -> list[str]:
    """按终端显示宽度折行，续行缩进；地址字符保留以便逐组核对。"""
    indent = " " * (len(text) - len(text.lstrip()) + 2)
    lines: list[str] = []
    current = ""
    for char in text:
        if display_width(current + char) > width:
            lines.append(current)
            current = indent
        current += char
    lines.append(current)
    return lines


def render_panel(family: str, mode: AddressMode, body: str) -> str:
    title = f"{family} / {MODE_LABELS[mode]}"
    width = panel_width()
    line = "-" * width
    body = "\n".join(part for row in body.splitlines() for part in wrap_line(row, width))
    title = "\n".join(wrap_line(title, width))
    return f"\n{line}\n{title}\n{line}\n{body}\n{line}\n"


def quantity_expression(count: int, version: int) -> str:
    if version == 6:
        if count > 0 and count & (count - 1) == 0:
            return f"2^{count.bit_length() - 1}"
        if count > 1 and (count + 1) & count == 0:
            return f"2^{(count + 1).bit_length() - 1} - 1"
        return str(count)
    return format_count(count)


def render_network(
    parsed: ParsedNetwork,
    ipv4_mode: IPv4Mode,
    ipv6_mode: IPv6Mode,
) -> str:
    network = parsed.network
    mode: AddressMode = ipv4_mode if network.version == 4 else ipv6_mode
    rows: list[tuple[str, str]] = [
        ("CIDR", f"{format_address(parsed.ip, mode)}/{network.prefixlen}"),
        ("范围", format_address_range(network.network_address, network.broadcast_address, mode)),
        (
            "可用数/总数",
            (
                f"{quantity_expression(usable_count(network), network.version)} / "
                f"{quantity_expression(network.num_addresses, network.version)}"
            ),
        ),
        ("网络地址", format_address(network.network_address, mode)),
        ("约定网关", format_address(network_gateway(network), mode)),
    ]
    if isinstance(network, ipaddress.IPv4Network):
        rows.append(("广播地址", format_address(network.broadcast_address, mode)))

    if isinstance(network, ipaddress.IPv4Network):
        rows.append(
            (
                "掩码",
                f"{format_address(parsed.ip, mode)} {format_address(network.netmask, mode)}",
            )
        )
        rows.append(
            (
                "反掩码",
                f"{format_address(parsed.ip, mode)} {format_address(network.hostmask, mode)}",
            )
        )

    label_width = max(display_width(label) for label, _ in rows)
    family = "IPv4" if network.version == 4 else "IPv6"
    lines = []
    for label, value in rows:
        row = f"  {pad_right(label, label_width)}  {value}"
        if display_width(row) > panel_width() and label == "范围":
            start, separator, end = value.partition("-")
            lines.extend([f"  {label}:", f"    起始: {start}"])
            if separator:
                lines.append(f"    结束: {end}")
        else:
            lines.append(row)
    body = "\n".join(lines)
    return render_panel(family, mode, body)


def render_range(parsed: ParsedRange, ipv4_mode: IPv4Mode, ipv6_mode: IPv6Mode) -> str:
    if parsed.exact_match:
        # 范围没有用户指定的主机地址，以网络地址复用原有网段字段及 /31、/32 语义。
        network = ipaddress.ip_interface(str(parsed.covering_network))
        return render_network(network, ipv4_mode, ipv6_mode)

    mode = ipv4_mode if parsed.start.version == 4 else ipv6_mode

    def describe(network: ipaddress.IPv4Network | ipaddress.IPv6Network) -> str:
        cidr = f"{format_address(network.network_address, mode)}/{network.prefixlen}"
        addresses = format_address_range(network.network_address, network.broadcast_address, mode)
        row = f"  {cidr} ({addresses})"
        if display_width(row) > panel_width():
            return (
                f"  {cidr}\n"
                f"    起始: {format_address(network.network_address, mode)}\n"
                f"    结束: {format_address(network.broadcast_address, mode)}"
            )
        return row

    label = "包含的CIDR网段:"
    lines = ["最小可覆盖它的CIDR网段:", describe(parsed.covering_network), label]
    lines.extend(describe(network) for network in parsed.contained_networks)
    if not parsed.contained_networks:
        lines.append("  无")
    return render_panel(f"IPv{parsed.start.version}", mode, "\n".join(lines))


def print_header(ipv4_mode: IPv4Mode, ipv6_mode: IPv6Mode) -> None:
    width = panel_width()
    print("=" * width)
    title = "  超级IP地址计算器"
    credit = "designed by StevenModin  "
    gap = max(2, width - display_width(title) - display_width(credit))
    print(title + " " * gap + credit)
    print("=" * width)
    print("\n".join(wrap_line(f"  IPv4 输出: {MODE_LABELS[ipv4_mode]}", width)))
    print("\n".join(wrap_line(f"  IPv6 输出: {MODE_LABELS[ipv6_mode]}", width)))
    print("-" * width)
    for text in (
        "  直接输入开始计算: CIDR | 单IP | IP+掩码 | IP1-IP2",
        "  基本命令:",
        "   query 批量查询 | union, intersect, diff 集合运算",
        "   help 查看用法 | mode 切换格式 | clear 清屏 | quit 退出 ",
        "  *注: 集合高级用法请查看 help, 退出将清除所有变量",
    ):
        print("\n".join(wrap_line(text, width)))
    print("=" * width)


def parse_ipv4_mode(value: str) -> IPv4Mode | None:
    return value if value in ("dec", "bin", "hex") else None


def parse_ipv6_mode(value: str) -> IPv6Mode | None:
    return value if value in ("hex", "bin", "full") else None


def switch_mode(
    family: str, value: str, ipv4_mode: IPv4Mode, ipv6_mode: IPv6Mode
) -> tuple[IPv4Mode, IPv6Mode]:
    if family == "4":
        mode = parse_ipv4_mode(value)
        if mode is not None:
            print(f"已切换 IPv4 输出为 {MODE_LABELS[mode]}")
            return mode, ipv6_mode
    elif family == "6":
        mode6 = parse_ipv6_mode(value)
        if mode6 is not None:
            print(f"已切换 IPv6 输出为 {MODE_LABELS[mode6]}")
            return ipv4_mode, mode6
    print("无效的输出格式，请使用 mode 4 dec/bin/hex 或 mode 6 hex/bin/full")
    return ipv4_mode, ipv6_mode


def choose_mode(ipv4_mode: IPv4Mode, ipv6_mode: IPv6Mode) -> tuple[IPv4Mode, IPv6Mode]:
    print()
    print("-" * panel_width())
    print("切换输出格式")
    print("-" * panel_width())
    print("  1) IPv4: dec / bin / hex")
    print("  2) IPv6: hex / bin / full")
    print("  直接回车取消")
    family = input("选择 1 或 2: ").strip()

    if family == "1":
        value = input("IPv4 输出格式(dec/bin/hex): ").strip().lower()
        if value:
            return switch_mode("4", value, ipv4_mode, ipv6_mode)

    if family == "2":
        value = input("IPv6 输出格式(hex/bin/full): ").strip().lower()
        if value:
            return switch_mode("6", value, ipv4_mode, ipv6_mode)

    print("未切换输出格式")
    return ipv4_mode, ipv6_mode


def run_session() -> None:
    from .batch import OPERATIONS, ask, create_session, run_batch
    from .sets import SetSession

    sets = SetSession()
    session = create_session(sets.variables) if sys.stdin.isatty() and sys.stdout.isatty() else None
    ipv4_mode: IPv4Mode = "dec"
    ipv6_mode: IPv6Mode = "hex"
    clear_screen()
    print_header(ipv4_mode, ipv6_mode)
    last_query: ParsedNetwork | ParsedRange | None = None

    def show_result(parsed: ParsedNetwork | ParsedRange) -> None:
        if isinstance(parsed, ParsedRange):
            print(render_range(parsed, ipv4_mode, ipv6_mode))
        else:
            print(render_network(parsed, ipv4_mode, ipv6_mode))

    while True:
        raw_text = (session.prompt("ip-calc> ") if session else ask("ip-calc>")).strip()
        command = raw_text.lower()

        if not raw_text:
            continue
        if command in ("q", "quit", "exit"):
            print("已退出")
            break
        if command in ("h", "help", "?"):
            print(f"\n{HELP_TEXT}\n")
            continue
        if command in ("c", "clear", "cls"):
            clear_screen()
            print_header(ipv4_mode, ipv6_mode)
            continue
        parts = command.split()
        if parts[0] in ("let", "calc", "vars", "show", "del"):
            try:
                arguments = raw_text.split(maxsplit=1)
                sets.run(parts[0], arguments[1] if len(arguments) == 2 else "")
            except (ValueError, OSError) as exc:
                print(f"集合操作失败: {exc}")
            continue
        if parts[0] in OPERATIONS:
            try:
                run_batch(raw_text.split(maxsplit=1))
            except (ValueError, OSError) as exc:
                print(f"批量处理失败: {exc}")
            continue
        if parts[0] in ("m", "mode"):
            previous_modes = ipv4_mode, ipv6_mode
            if len(parts) == 1:
                ipv4_mode, ipv6_mode = choose_mode(ipv4_mode, ipv6_mode)
            elif len(parts) == 3:
                ipv4_mode, ipv6_mode = switch_mode(parts[1], parts[2], ipv4_mode, ipv6_mode)
            else:
                print("用法: mode，或 mode 4 hex / mode 6 full")
            if previous_modes != (ipv4_mode, ipv6_mode):
                print_header(ipv4_mode, ipv6_mode)
                if last_query is not None:
                    show_result(last_query)
            continue

        try:
            parsed = parse_query(raw_text)
        except ValueError as exc:
            print(f"输入无效: {exc}")
            continue

        last_query = parsed
        show_result(parsed)


def main() -> None:
    # 统一覆盖主提示和模式子菜单，EOF/Ctrl+C 都以正常退出处理。
    try:
        run_session()
    except EOFError, KeyboardInterrupt:
        print("\n已退出")
