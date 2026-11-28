"""验证范围查询及原有功能；在 cli/ 下运行 uv run python -m unittest tests.test_calc。"""

import io
import ipaddress
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from ip_calc import calc


class RangeTests(unittest.TestCase):
    def test_help_explains_covering_and_contained_networks(self) -> None:
        self.assertIn("最小可覆盖它的CIDR网段：", calc.HELP_TEXT)
        self.assertIn("包含的CIDR网段：", calc.HELP_TEXT)
        self.assertIn("可能包含输入以外的地址", calc.HELP_TEXT)
        self.assertIn("10.1.1.2/31 和 10.1.1.4/31", calc.HELP_TEXT)
        self.assertIn("不穷举所有更小子网", calc.HELP_TEXT)
        self.assertNotIn("最大完整子网", calc.HELP_TEXT)

    def test_acceptance_examples(self) -> None:
        cases = [
            ("10.1.1.0-10.1.1.3", "10.1.1.0/30", True, ["10.1.1.0/30"]),
            ("10.1.1.2-10.1.1.5", "10.1.1.0/29", False, ["10.1.1.2/31", "10.1.1.4/31"]),
            (
                "10.1.1.2-10.1.1.12",
                "10.1.1.0/28",
                False,
                ["10.1.1.2/31", "10.1.1.4/30", "10.1.1.8/30", "10.1.1.12/32"],
            ),
            (
                "10.1.1.2-10.1.1.15",
                "10.1.1.0/28",
                False,
                ["10.1.1.2/31", "10.1.1.4/30", "10.1.1.8/29"],
            ),
            (
                "10.1.1.4-10.1.1.11",
                "10.1.1.0/28",
                False,
                ["10.1.1.4/30", "10.1.1.8/30"],
            ),
            ("10.1.1.1-10.1.1.2", "10.1.1.0/30", False, ["10.1.1.1/32", "10.1.1.2/32"]),
            ("10.1.1.4-10.1.1.5", "10.1.1.4/31", True, ["10.1.1.4/31"]),
            ("10.1.1.5-10.1.1.5", "10.1.1.5/32", True, ["10.1.1.5/32"]),
            (
                "10.1.1.252-10.1.2.3",
                "10.1.0.0/22",
                False,
                ["10.1.1.252/30", "10.1.2.0/30"],
            ),
            ("0.0.0.0-255.255.255.255", "0.0.0.0/0", True, ["0.0.0.0/0"]),
            (" 10.1.1.0 - 10.1.1.3 ", "10.1.1.0/30", True, ["10.1.1.0/30"]),
        ]
        for raw, cover, exact, contained in cases:
            with self.subTest(raw=raw):
                parsed = calc.parse_query(raw)
                self.assertIsInstance(parsed, calc.ParsedRange)
                assert isinstance(parsed, calc.ParsedRange)
                self.assertEqual(str(parsed.covering_network), cover)
                self.assertEqual(parsed.exact_match, exact)
                self.assertEqual([str(n) for n in parsed.contained_networks], contained)

    def test_invalid_input(self) -> None:
        cases = [
            ("10.1.1.5-10.1.1.2", "起始地址不能大于结束地址"),
            ("10.1.1.256-10.1.2.3", "IPv4 地址无效"),
            ("10.1.1.01-10.1.1.3", "IPv4 地址无效"),
            ("-10.1.1.3", "同时提供"),
            ("10.1.1.0-", "同时提供"),
            ("10.1.1.0--10.1.1.3", "一个连字符"),
            ("10.1.1.0-10.1.1.3-10.1.1.4", "一个连字符"),
            ("10.1.1.0/30-10.1.1.3", "不能附加"),
            ("10.1.1.0-10.1.1.3 255.255.255.0", "不能附加"),
            ("10.1.1.0-10.1.1.3 inv", "不能附加"),
            ("2001:db8::2-2001:db8::1", "起始地址不能大于结束地址"),
            ("10.1.1.0-2001:db8::1", "IPv6"),
            ("2001:db8::-10.1.1.3", "IPv6"),
        ]
        for raw, message in cases:
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, message):
                calc.parse_query(raw)

    def test_subnet_invariants(self) -> None:
        # 穷举小地址空间作为独立覆盖基准，检查所有端点组合和不对齐边界。
        base = int(ipaddress.IPv4Address("10.1.1.0"))
        for start_offset in range(32):
            for end_offset in range(start_offset, 32):
                start = ipaddress.IPv4Address(base + start_offset)
                end = ipaddress.IPv4Address(base + end_offset)
                parsed = calc.parse_ipv4_range(f"{start}-{end}")
                cover = parsed.covering_network
                with self.subTest(start=start, end=end):
                    self.assertIn(start, cover)
                    self.assertIn(end, cover)
                    if cover.prefixlen < 32:
                        self.assertFalse(any(start in n and end in n for n in cover.subnets()))
                    expected = set(range(int(start), int(end) + 1))
                    actual: set[int] = set()
                    previous_end = base - 1
                    for network in parsed.contained_networks:
                        self.assertGreater(int(network.network_address), previous_end)
                        previous_end = int(network.broadcast_address)
                        parent = network.supernet()
                        self.assertFalse(
                            start <= parent.network_address and parent.broadcast_address <= end
                        )
                        actual.update(int(address) for address in network)
                    self.assertEqual(actual, expected)

    def test_large_non_exact_range(self) -> None:
        parsed = calc.parse_ipv4_range("0.0.0.1-255.255.255.254")
        self.assertEqual(str(parsed.covering_network), "0.0.0.0/0")
        self.assertFalse(parsed.exact_match)
        self.assertEqual(str(parsed.contained_networks[0]), "0.0.0.1/32")
        self.assertEqual(str(parsed.contained_networks[-1]), "255.255.255.254/32")
        self.assertEqual(sum(n.num_addresses for n in parsed.contained_networks), 2**32 - 2)
        self.assertLessEqual(len(parsed.contained_networks), 64)

    def test_exact_rendering_preserves_network_fields(self) -> None:
        for raw in (
            "10.1.1.0-10.1.1.3",
            "10.1.1.4-10.1.1.5",
            "10.1.1.5-10.1.1.5",
            "0.0.0.0-255.255.255.255",
        ):
            parsed = calc.parse_ipv4_range(raw)
            for mode in ("dec", "bin", "hex"):
                with self.subTest(raw=raw, mode=mode):
                    output = calc.render_range(parsed, mode, "hex")
                    normal = calc.render_network(
                        ipaddress.ip_interface(
                            f"{parsed.start}/{parsed.covering_network.prefixlen}"
                        ),
                        mode,
                        "hex",
                    )
                    self.assertEqual(output, normal)
                    self.assertNotIn("精确匹配网段", output)
                    self.assertNotIn("最小可覆盖它的CIDR网段", output)

    def test_non_exact_rendering(self) -> None:
        parsed = calc.parse_ipv4_range("10.1.1.2-10.1.1.12")
        for mode, cover, child, end in (
            ("dec", "10.1.1.0", "10.1.1.4", "10.1.1.7"),
            ("hex", "0A.01.01.00", "0A.01.01.04", "0A.01.01.07"),
            (
                "bin",
                "00001010.00000001.00000001.00000000",
                "00001010.00000001.00000001.00000100",
                "00001010.00000001.00000001.00000111",
            ),
        ):
            with self.subTest(mode=mode):
                output = calc.render_range(parsed, mode, "full")
                self.assertIn(f"最小可覆盖它的CIDR网段:\n  {cover}/28", output)
                if mode == "bin":
                    self.assertIn(f"  {child}/30", output)
                    self.assertIn(f"起始: {child}", output)
                    self.assertIn(f"结束: {end}", output)
                else:
                    self.assertIn(f"  {child}/30 ({child}-{end})", output)
                for label in ("网关", "广播地址", "可用", "反掩码", "精确匹配网段"):
                    self.assertNotIn(label, output)
        output = calc.render_range(calc.parse_ipv4_range("10.1.1.2-10.1.1.5"), "dec", "hex")
        self.assertIn("包含的CIDR网段:\n  10.1.1.2/31", output)
        self.assertIn("10.1.1.4/31", output)


class CompatibilityTests(unittest.TestCase):
    def test_existing_inputs(self) -> None:
        cases = [
            ("10.1.1.1", "10.1.1.1", "10.1.1.1/32"),
            ("10.1.1.1/24", "10.1.1.1", "10.1.1.0/24"),
            ("10.1.1.1 255.255.255.0", "10.1.1.1", "10.1.1.0/24"),
            ("10.1.1.1 0.0.0.255 inv", "10.1.1.1", "10.1.1.0/24"),
            ("10.1.1.1 0.0.0.255 i", "10.1.1.1", "10.1.1.0/24"),
            ("2001:db8::", "2001:db8::", "2001:db8::/128"),
            ("2001:db8::1/32", "2001:db8::1", "2001:db8::/32"),
        ]
        for raw, address, network in cases:
            with self.subTest(raw=raw):
                parsed = calc.parse_query(raw)
                assert isinstance(parsed, calc.ParsedNetwork)
                self.assertEqual(str(parsed.ip), address)
                self.assertEqual(str(parsed.network), network)
                output = calc.render_network(parsed, "dec", "hex")
                self.assertIn("网关", output)
                self.assertIn(f"{address}/{parsed.network.prefixlen}", output)
                if parsed.network.version == 6:
                    self.assertNotIn("广播地址", output)
                    self.assertNotIn("掩码", output)

    def test_interactive_session(self) -> None:
        inputs = [
            "",
            "help",
            "mode",
            "1",
            "hex",
            "10.1.1.5-10.1.1.2",
            "10.1.1.0-10.1.1.3",
            "cls",
            "10.1.1.2-10.1.1.5",
            "2001:db8::",
            "q",
        ]
        output = io.StringIO()
        with (
            patch("builtins.input", side_effect=inputs),
            patch.object(calc, "clear_screen") as clear,
            patch.object(calc.sys.stdin, "isatty", return_value=False),
            redirect_stdout(output),
        ):
            calc.main()
        text = output.getvalue()
        self.assertEqual(clear.call_count, 2)
        self.assertIn("IPv6 范围使用完整端点", text)
        self.assertIn("输入无效: 起始地址不能大于结束地址", text)
        self.assertRegex(text, r"CIDR\s+0A\.01\.01\.00/30")
        self.assertNotIn("精确匹配网段", text)
        self.assertIn("最小可覆盖它的CIDR网段:\n  0A.01.01.00/29", text)
        self.assertIn("IPv6 / 十六进制", text)
        self.assertIn("已退出", text)


class ValidationTests(unittest.TestCase):
    def test_all_mask_prefixes_and_inverse_masks(self) -> None:
        for prefix in range(33):
            network = ipaddress.IPv4Network(f"10.1.1.1/{prefix}", strict=False)
            for raw in (
                f"10.1.1.1 {network.netmask}",
                f"10.1.1.1/{network.netmask}",
                f"10.1.1.1 {network.hostmask} inv",
            ):
                with self.subTest(raw=raw):
                    parsed = calc.parse_query(raw)
                    assert isinstance(parsed, calc.ParsedNetwork)
                    self.assertEqual(parsed.network, network)

    def test_rejects_reversed_and_noncontiguous_masks(self) -> None:
        for raw in (
            "10.1.1.1 0.0.0.255",
            "10.1.1.1/0.0.0.255",
            "10.1.1.1 255.255.255.0 inv",
            "10.1.1.1 255.0.255.0",
            "10.1.1.1 0.255.0.255 inv",
            "10.1.1.1 255.255.255.0 typo",
            "10.1.1.1/33",
            "2001:db8::/129",
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                calc.parse_query(raw)

    def test_host_boundaries(self) -> None:
        cases = (
            ("0.0.0.0/0", 2**32 - 2),
            ("10.1.1.0/30", 2),
            ("10.1.1.0/31", 2),
            ("10.1.1.1/32", 1),
            ("::/0", 2**128 - 1),
            ("2001:db8::/126", 3),
            ("2001:db8::/127", 2),
            ("2001:db8::/128", 1),
        )
        for cidr, count in cases:
            with self.subTest(cidr=cidr):
                network = ipaddress.ip_network(cidr)
                self.assertEqual(calc.usable_count(network), count)

    def test_network_result_field_order(self) -> None:
        for raw, labels in (
            (
                "10.1.1.1/24",
                [
                    "CIDR",
                    "范围",
                    "可用数/总数",
                    "网络地址",
                    "约定网关",
                    "广播地址",
                    "掩码",
                    "反掩码",
                ],
            ),
            ("2001:db8::1/126", ["CIDR", "范围", "可用数/总数", "网络地址", "约定网关"]),
        ):
            with self.subTest(raw=raw), patch.object(calc, "panel_width", return_value=120):
                output = calc.render_network(calc.parse_network(raw), "dec", "hex")
                positions = [output.index(label) for label in labels]
                self.assertEqual(positions, sorted(positions))
                self.assertNotIn("可用范围", output)
        self.assertIn(
            "254 / 256", calc.render_network(calc.parse_network("10.1.1.1/24"), "dec", "hex")
        )

    def test_long_results_fit_terminal_and_preserve_addresses(self) -> None:
        for width in (24, 40, 72, 120):
            with (
                self.subTest(width=width),
                patch.object(
                    calc.shutil,
                    "get_terminal_size",
                    return_value=os.terminal_size((width, 24)),
                ),
            ):
                parsed = calc.parse_network("2001:db8::1/64")
                output = calc.render_network(parsed, "dec", "bin")
                self.assertLessEqual(
                    max(calc.display_width(s) for s in output.splitlines()),
                    min(width, 72),
                )
                self.assertIn("起始:", output)
                self.assertIn("结束:", output)
                self.assertIn("可用数/总数", output)
                # 续行可拆开长地址，但拼接后必须保留完整的 128 位值。
                joined = "".join(output.split())
                self.assertIn(calc.format_address(parsed.ip, "bin") + "/64", joined)
                range_output = calc.render_range(
                    calc.parse_ipv4_range("10.1.1.2-10.1.1.12"), "bin", "hex"
                )
                self.assertLessEqual(
                    max(calc.display_width(s) for s in range_output.splitlines()),
                    min(width, 72),
                )


class InteractionTests(unittest.TestCase):
    def run_commands(self, inputs: list[str | BaseException]) -> str:
        output = io.StringIO()
        with (
            patch("builtins.input", side_effect=inputs),
            patch.object(calc, "clear_screen"),
            patch.object(calc.sys.stdin, "isatty", return_value=False),
            redirect_stdout(output),
        ):
            calc.main()
        return output.getvalue()

    def test_shortcuts_replay_last_valid_query(self) -> None:
        output = self.run_commands(
            ["10.1.1.1/24", "invalid", "MODE 4 HEX", "mode 6 full", "m 4 bin", "q"]
        )
        self.assertIn("输入无效:", output)
        self.assertRegex(output, r"CIDR\s+0A\.01\.01\.01/24")
        self.assertEqual(output.count("约定网关"), 4)
        self.assertIn("00001010.00000001.00000001.00000001/24", "".join(output.split()))

    def test_invalid_or_cancelled_modes_keep_current_format(self) -> None:
        output = self.run_commands(
            ["10.1.1.1/24", "mode 4 full", "mode 5 hex", "mode 4", "mode", "1", "", "q"]
        )
        self.assertEqual(output.count("约定网关"), 1)
        self.assertIn("用法:", output)
        self.assertIn("未切换输出格式", output)

    def test_eof_and_interrupt_in_all_prompts(self) -> None:
        for error in (EOFError(), KeyboardInterrupt()):
            for preceding in ([], ["mode"], ["mode", "1"], ["mode", "2"]):
                with self.subTest(error=type(error), preceding=preceding):
                    self.assertIn("已退出", self.run_commands([*preceding, error]))

    def test_terminal_mode_menu_uses_standard_input(self) -> None:
        with (
            redirect_stdout(io.StringIO()),
            patch.object(calc.sys.stdin, "isatty", return_value=True),
            patch.object(calc.sys.stdout, "isatty", return_value=True),
            patch("builtins.input", side_effect=["mode", "2", "full", "q"]) as read,
            patch.object(calc, "clear_screen"),
        ):
            calc.main()
        self.assertEqual(read.call_count, 4)
        self.assertEqual(read.call_args_list[2].args, ("IPv6 输出格式(hex/bin/full): ",))

    def test_clear_failure_and_redirected_output(self) -> None:
        with (
            patch.object(calc.sys.stdout, "isatty", return_value=True),
            patch.object(calc.subprocess, "run") as command,
        ):
            calc.clear_screen()
            self.assertNotIn("stdout", command.call_args.kwargs)
        with (
            patch.object(calc.sys.stdout, "isatty", return_value=True),
            patch.object(calc.subprocess, "run", side_effect=FileNotFoundError),
        ):
            calc.clear_screen()
        with (
            patch.object(calc.sys.stdout, "isatty", return_value=False),
            patch.object(calc.subprocess, "run") as command,
        ):
            calc.clear_screen()
            command.assert_not_called()


if __name__ == "__main__":
    unittest.main()
