"""验证批量模板、精确集合算法和导出；在 cli/ 下运行 uv run python -m unittest tests.test_batch。"""

import csv
import io
import random
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from prompt_toolkit.completion import CompleteEvent
from prompt_toolkit.document import Document

from ip_calc import batch, calc


class BatchTests(unittest.TestCase):
    def test_concise_columns_and_address_ranges(self):
        expected = [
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
        ]
        entries, _ = batch.parse_document("58.56.128.0/18\n122.4.70.0-122.4.86.255", "query")
        exact, interval = [batch.result_row(e.interval) for e in entries]
        self.assertEqual(list(exact), expected)
        self.assertEqual(exact["CIDR"], "58.56.128.0/18")
        self.assertEqual(exact["IP地址段"], "58.56.128.0-58.56.191.255")
        self.assertEqual(exact["最小可覆盖它的CIDR网段"], "")
        self.assertEqual(exact["包含的CIDR网段"], "")
        self.assertEqual(interval["CIDR"], "")
        self.assertEqual(interval["IP地址段"], "122.4.70.0-122.4.86.255")
        self.assertEqual(interval["起始IP"], "122.4.70.0")
        self.assertEqual(interval["终止IP"], "122.4.86.255")
        self.assertEqual(interval["网络地址"], "")
        self.assertEqual(interval["最小可覆盖它的CIDR网段"], "122.4.64.0/19")
        for version, start, end, expected in (
            (4, 1, 1, "0.0.0.1"),
            (6, 0, 1, "::-::1"),
        ):
            row = batch.result_row(batch.Interval(version, start, end))
            self.assertEqual(row["IP地址段"], expected)
            self.assertTrue(row["CIDR"])

    def test_formats(self):
        for text in ("10.1.1.1-255", "10.1.1.1-10.1.1.255"):
            parsed = calc.parse_query(text)
            assert isinstance(parsed, calc.ParsedRange)
            self.assertEqual(
                int(parsed.end),
                int(calc.ipaddress.ip_address("10.1.1.255")),
            )
        parsed = calc.parse_query("::-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff")
        assert isinstance(parsed, calc.ParsedRange)
        self.assertEqual(str(parsed.covering_network), "::/0")
        self.assertTrue(parsed.exact_match)
        for text in (
            "fe80::1%1",
            "::1-10.1.1.1",
            "::2-::1",
            "10.1.1.255-1",
            "10.1.1.1-256",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                calc.parse_query(text)

    def test_structure_and_comments(self):
        entries, warnings = batch.parse_document(
            "#提示\n[A]\n10.0.0.1 #说明\nwrong\n[B]\n::1", "diff"
        )
        self.assertEqual([e.line for e in entries], [3, 6])
        self.assertEqual(warnings[0]["行号"], "4")
        for text in ("[A]\n[A]\n[B]", "10.0.0.1\n[A]\n[B]", "[A]", "[A]\n[C]\n[B]"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                batch.parse_document(text, "diff")
        for op in batch.OPERATIONS:
            if op == "intersect":
                with self.assertRaisesRegex(ValueError, "不能为空"):
                    batch.parse_document(batch.template(op), op)
                continue
            entries, warnings = batch.parse_document(batch.template(op), op)
            self.assertEqual((entries, warnings), ([], []))
            if op == "query":
                self.assertEqual(batch.calculate(entries, op), ([], "query"))
                continue
            with self.assertRaises(ValueError):
                batch.calculate(entries, op)

    def test_multiple_intersection_groups(self):
        text = (
            "[A]\n10.0.0.0/16\n[C]\n10.0.0.0/24\n[AA]\n10.0.0.128/25\n[ZZ]\n10.0.0.128-10.0.0.191"
        )
        entries, warnings = batch.parse_document(text, "intersect")
        result, actual = batch.calculate(entries, "intersect")
        self.assertFalse(warnings)
        self.assertEqual(actual, "A ∩ C ∩ AA ∩ ZZ")
        self.assertEqual([batch.result_row(i)["CIDR"] for i in result], ["10.0.0.128/26"])
        reverse_groups = [
            entry for group in ("ZZ", "AA", "C", "A") for entry in entries if entry.group == group
        ]
        self.assertEqual(batch.calculate(reverse_groups, "intersect")[0], result)

    def test_intersection_validates_all_groups_before_empty_result(self):
        for tail in ("[C]", "[C]\nwrong", "[A]\n::1", "[a]\n::1", "[A1]\n::1"):
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                batch.parse_document("[A]\n10.0.0.1\n[B]\n::1\n" + tail, "intersect")
        with self.assertRaisesRegex(ValueError, "至少"):
            batch.parse_document("[AA]\n::1", "intersect")
        entries, _ = batch.parse_document("[C]\n10.0.0.1\n[E]\n::1", "intersect")
        self.assertEqual(batch.calculate(entries, "intersect")[0], [])

    def test_many_intersection_groups_without_cap(self):
        names = ["A" * n for n in range(1, 101)]
        entries, _ = batch.parse_document(
            "\n".join(f"[{name}]\n::/0" for name in names), "intersect"
        )
        result, _ = batch.calculate(entries, "intersect")
        self.assertEqual([batch.result_row(i)["CIDR"] for i in result], ["::/0"])

    def test_difference_direction(self):
        cases = [
            ("10.0.0.0/25", "10.0.0.0/24", "B - A", ["10.0.0.128/25"]),
            ("10.0.0.0/24", "10.0.0.0/24", "A - B", []),
            (
                "10.0.0.0/24",
                "10.0.0.1",
                "A - B",
                ["10.0.0.0/32", "10.0.0.2-10.0.0.255"],
            ),
            ("10.0.0.1", "10.0.1.1", "A - B", ["10.0.0.1/32"]),
            ("10.0.0.1-10.0.0.5", "10.0.0.3-10.0.0.7", "A - B", ["10.0.0.1-10.0.0.2"]),
        ]
        for a, b, actual, expected in cases:
            with self.subTest(a=a, b=b):
                entries, _ = batch.parse_document(f"[A]\n{a}\n[B]\n{b}", "diff")
                result, direction = batch.calculate(entries, "diff")
                self.assertEqual(direction, actual)
                self.assertEqual(
                    [
                        (batch.result_row(i)["CIDR"] or batch.result_row(i)["IP地址段"])
                        for i in result
                    ],
                    expected,
                )

    def test_interval_algebra_against_small_sets(self):
        rng = random.Random(48)

        def expand(items):
            return {(i.version, n) for i in items for n in range(i.start, i.end + 1)}

        for _ in range(200):
            groups = [
                batch.merge(
                    [
                        batch.Interval(v, *sorted((rng.randrange(32), rng.randrange(32))))
                        for v in (4, 6)
                        for _ in range(4)
                    ]
                )
                for _ in range(2)
            ]
            a, b = groups
            self.assertEqual(expand(batch.subtract(a, b)), expand(a) - expand(b))
            self.assertEqual(expand(batch.merge(a + b)), expand(a) | expand(b))
            self.assertEqual(expand(batch.subtract(a, batch.subtract(a, b))), expand(a) & expand(b))

    def test_export_and_counts(self):
        entries, warnings = batch.parse_document("::/64\n10.0.0.1-2\ninvalid", "query")
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "out.csv"
            report = batch.export(output, entries, warnings, "query")
            self.assertIn("无效输入已在原位置记录", report)
            self.assertIn("输出记录：3", report)
            with output.open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(rows[0]["总数"], "2^64")
            self.assertEqual(rows[0]["可用数"], "2^64 - 1")
            self.assertEqual(rows[1]["CIDR"], "")
            self.assertEqual(rows[1]["约定网关"], "")
            self.assertEqual(rows[1]["包含的CIDR网段"], "10.0.0.1/32\n10.0.0.2/32")
            self.assertTrue(rows[-2]["说明"].startswith("WARNING："))
            self.assertTrue(rows[-1]["说明"].startswith("汇总："))
            self.assertIn("\n", rows[-1]["说明"])
            self.assertNotIn("\\n", rows[-1]["说明"])
            self.assertEqual([file.name for file in Path(temp).iterdir()], ["out.csv"])
        for prefix, expected in ((127, "2^1"), (128, "2^0")):
            row = batch.result_row(batch.Interval(6, 0, 2 ** (128 - prefix) - 1))
            self.assertEqual(row["可用数"], expected)

    def test_union_and_mixed_families(self):
        entries, _ = batch.parse_document("10.0.0.0/25\n10.0.0.128/25\n::/0\n::1", "union")
        result, _ = batch.calculate(entries, "union")
        self.assertEqual(
            [(batch.result_row(i)["CIDR"] or batch.result_row(i)["IP地址段"]) for i in result],
            ["10.0.0.0/24", "::/0"],
        )

    def test_completion(self):
        completions = list(
            batch.CommandCompleter().get_completions(Document("di"), CompleteEvent())
        )
        self.assertEqual([item.text for item in completions], ["diff"])

    def test_prompt_has_real_newline_without_terminal_echo(self):
        output = io.StringIO()
        with (
            patch("builtins.input", return_value="") as read,
            patch.object(batch.sys.stdin, "isatty", return_value=False),
            redirect_stdout(output),
        ):
            batch.ask("保存后回车读取，[c] cancel 取消:")
            print("读取完成")
        read.assert_called_once_with("保存后回车读取，[c] cancel 取消: ")
        self.assertEqual(output.getvalue(), "\n读取完成\n")

    def test_union_summary_has_no_group_labels(self):
        entries, _ = batch.parse_document("10.0.0.1\n10.0.0.2", "union")
        with (
            patch("builtins.input", side_effect=AssertionError("不应额外询问")),
            patch.object(batch.Path, "read_text", return_value="10.0.0.1\n10.0.0.2"),
            patch.object(batch, "export", return_value="操作：并集\n结果条数：1\n"),
            redirect_stdout(io.StringIO()) as output,
        ):
            batch.run_batch(["union", "source.txt"])
        self.assertNotIn("；A", output.getvalue())
        self.assertNotIn("B 0", output.getvalue())
        self.assertEqual(batch.calculate(entries, "union")[1], "并集")

    def test_short_cancel_at_each_prompt(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "input.txt"
            path.write_text("10.0.0.1", encoding="utf-8")
            cases = [(["query"], ["c"])]
            for args, answers in cases:
                with (
                    self.subTest(args=args, answers=answers),
                    patch("builtins.input", side_effect=answers),
                    patch.object(batch, "export") as export,
                    patch.object(batch, "open_editor"),
                    redirect_stdout(io.StringIO()),
                ):
                    batch.run_batch(args)
                    export.assert_not_called()

    def test_short_edit_after_invalid_sets(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "input.txt"
            path.write_text("[A]\n[B]", encoding="utf-8")
            for alias in ("e", "E", "edit"):
                with (
                    self.subTest(alias=alias),
                    patch("builtins.input", side_effect=[alias, "C"]),
                    patch.object(batch, "open_editor") as editor,
                    patch.object(batch, "export") as export,
                    redirect_stdout(io.StringIO()),
                ):
                    batch.run_batch(["diff", str(path)])
                    editor.assert_called_once_with(path)
                    export.assert_not_called()

    def test_single_editor_for_two_sets(self):
        with tempfile.TemporaryDirectory() as temp:

            def edit(path):
                self.assertIn("[A]", path.read_text(encoding="utf-8-sig"))
                path.write_text("[A]\n10.0.0.0/24\n[B]\n10.0.0.1", encoding="utf-8")

            with (
                patch.object(batch, "open_editor", side_effect=edit) as editor,
                patch.object(batch.Path, "cwd", return_value=Path(temp)),
                patch("builtins.input", side_effect=[""]),
                redirect_stdout(io.StringIO()),
            ):
                batch.run_batch(["intersect"])
            editor.assert_called_once()
            result = next(Path(temp).glob("intersect_*.csv"))
            with result.open(encoding="utf-8-sig", newline="") as stream:
                self.assertEqual(next(csv.DictReader(stream))["CIDR"], "10.0.0.1/32")

    def test_empty_result_is_success(self):
        entries, _ = batch.parse_document("[A]\n10.0.0.1\n[B]\n::1", "intersect")
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "out.csv"
            report = batch.export(output, entries, [], "intersect")
            self.assertIn("结果条数：0", report)
            with output.open(encoding="utf-8-sig", newline="") as stream:
                self.assertEqual(
                    [row["说明"].splitlines()[0] for row in csv.DictReader(stream)],
                    ["汇总："],
                )

    def test_csv_quoting_and_formula_protection(self):
        entries, _ = batch.parse_document('10.0.0.1 # 说明含逗号,和"引号"', "query")
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "out.csv"
            batch.export(
                output,
                entries,
                [{"集合": "A", "行号": "2", "原始输入": "=1+1", "原因": "错误"}],
                "query",
            )
            with output.open(encoding="utf-8-sig", newline="") as stream:
                self.assertEqual(next(csv.DictReader(stream))["CIDR"], "10.0.0.1/32")
            with output.open(encoding="utf-8-sig", newline="") as stream:
                self.assertEqual("原始输入：=1+1" in list(csv.DictReader(stream))[1]["说明"], True)

    def test_workflow_diff_errors_require_explicit_continue(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "input.txt"
            path.write_text("[A]\n10.0.0.0/25\ninvalid\n[B]\n10.0.0.0/24", encoding="utf-8")
            with (
                patch("builtins.input", return_value=""),
                patch.object(batch, "export") as export,
                redirect_stdout(io.StringIO()),
            ):
                batch.run_batch(["diff", str(path)])
            export.assert_not_called()
            with (
                patch("builtins.input", side_effect=["y"]),
                patch.object(batch.Path, "cwd", return_value=Path(temp)),
                redirect_stdout(io.StringIO()),
            ):
                batch.run_batch(["diff", str(path)])
            with next(Path(temp).glob("diff_*.csv")).open(
                encoding="utf-8-sig", newline=""
            ) as stream:
                rows = list(csv.DictReader(stream))
            self.assertIn("实际运算：B - A", rows[-1]["说明"])

    def test_query_preserves_order_duplicates_errors_and_source(self):
        text = (
            "# 忽略注释\n\n::1\n10.0.0.128/25\ninvalid\n"
            "10.0.0.0/24 # 保留来源\n[A]\n::1\n10.0.0.0/25\n"
        )
        entries, warnings = batch.parse_document(text, "query")
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "query.csv"
            report = batch.export(output, entries, warnings, "query")
            with output.open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 8)  # 七条输入记录及一条汇总。
        self.assertEqual(
            [row["CIDR"] for row in rows[:-1]],
            [
                "::1/128",
                "10.0.0.128/25",
                "",
                "10.0.0.0/24",
                "",
                "::1/128",
                "10.0.0.0/25",
            ],
        )
        for row, line in zip(rows[:-1], range(3, 10), strict=True):
            self.assertIn(f"第 {line} 行", row["说明"])
        self.assertIn("# 保留来源", rows[3]["说明"])
        self.assertIn("原始输入：[A]", rows[4]["说明"])
        for row in (rows[2], rows[4]):
            self.assertTrue(row["说明"].startswith("WARNING："))
            self.assertTrue(all(value == "" for key, value in row.items() if key != "说明"))
        self.assertIn("输出记录：7", report)
        self.assertIn("有效输入：5", report)

    def test_query_all_invalid_and_empty_inputs(self):
        for text, count in (("invalid\n[A]\n=1+1", 3), ("\n# 空文件", 0)):
            with self.subTest(text=text), tempfile.TemporaryDirectory() as temp:
                entries, warnings = batch.parse_document(text, "query")
                output = Path(temp) / "query.csv"
                batch.export(output, entries, warnings, "query")
                with output.open(encoding="utf-8-sig", newline="") as stream:
                    rows = list(csv.DictReader(stream))
                self.assertEqual(len(rows), count + 1)
                self.assertTrue(all(row["说明"].startswith("WARNING：") for row in rows[:-1]))

    def test_query_workflow_continues_with_all_invalid_records(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "invalid.txt"
            path.write_text("bad\n[A]", encoding="utf-8")
            with (
                patch.object(batch, "ask", return_value="") as ask,
                patch.object(batch.Path, "cwd", return_value=Path(temp)),
                redirect_stdout(io.StringIO()),
            ):
                batch.run_batch(["query", str(path)])
            self.assertIn("保留错误记录并继续", ask.call_args.args[0])
            with next(Path(temp).glob("query_*.csv")).open(
                encoding="utf-8-sig", newline=""
            ) as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 3)

    def test_direct_commands_and_paths_complete(self):
        completer = batch.CommandCompleter()
        completions = list(completer.get_completions(Document(""), CompleteEvent()))
        names = {item.text for item in completions}
        self.assertTrue(set(batch.OPERATIONS) <= names)
        self.assertNotIn("batch", names)
        for text, expected in (
            ("query ", ""),
            ('UNION "D:/my data/i', '"D:/my data/i'),
            ("intersect D:/file", "D:/file"),
            ("diff\tfile", "file"),
        ):
            with self.subTest(text=text), patch.object(batch, "PathCompleter") as paths:
                paths.return_value.get_completions.return_value = []
                list(completer.get_completions(Document(text), CompleteEvent()))
                self.assertEqual(
                    paths.return_value.get_completions.call_args.args[0].text, expected
                )

    def test_no_operation_menu(self):
        with patch.object(batch, "ask", side_effect=AssertionError("不应打开菜单")):
            for args in ([], ["batch"], ["wrong"]):
                with self.assertRaises(ValueError):
                    batch.run_batch(args)

    def test_main_dispatches_direct_operations_with_whole_path(self):
        commands = [f'{op.upper()} "D:/my data/source.txt"' for op in batch.OPERATIONS]
        with (
            patch.object(calc, "clear_screen"),
            patch.object(calc.sys.stdin, "isatty", return_value=False),
            patch("builtins.input", side_effect=[*commands, "q"]),
            patch.object(batch, "run_batch") as run,
            redirect_stdout(io.StringIO()),
        ):
            calc.main()
        self.assertEqual(
            [call.args[0] for call in run.call_args_list],
            [[op.upper(), '"D:/my data/source.txt"'] for op in batch.OPERATIONS],
        )


if __name__ == "__main__":
    unittest.main()
