"""验证集合表达式、变量事务和交互导出；在 cli/ 下运行 uv run python -m unittest tests.test_sets。"""

import csv
import io
import random
import tempfile
import unittest
from contextlib import chdir, redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from prompt_toolkit.completion import CompleteEvent
from prompt_toolkit.document import Document

from ip_calc import batch, calc, sets


def intervals(text: str) -> tuple[batch.Interval, ...]:
    entries, warnings = batch.parse_document(text, "union")
    assert not warnings
    return tuple(batch.merge([entry.interval for entry in entries]))


class ExpressionTests(unittest.TestCase):
    def setUp(self):
        self.variables = {
            "A": intervals("0.0.0.0-9\n::/0"),
            "B": intervals("0.0.0.5-14"),
            "C": intervals("0.0.0.8-11\n::1"),
            "D": (),
            "AA": intervals("0.0.0.20"),
        }

    def test_precedence_parentheses_and_associativity(self):
        for expression, expected in (
            ("A v B ^ C", "0.0.0.0-11\n::/0"),
            ("A - B ^ C", "0.0.0.0-7\n::/0"),
            ("A v B - C", "0.0.0.0-9\n0.0.0.12-14\n::/0"),
            (
                "(A v B) - C",
                "0.0.0.0-7\n0.0.0.12-14\n::\n::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff",
            ),
            ("A-B-C", "0.0.0.0-4\n::\n::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff"),
            ("Av(B^C)-D", "0.0.0.0-11\n::/0"),
            ("AA v D", "0.0.0.20"),
        ):
            with self.subTest(expression=expression):
                self.assertEqual(
                    tuple(sets.evaluate(expression, self.variables)),
                    intervals(expected),
                )

    def test_strict_difference_and_empty_sets(self):
        variables = {
            "A": intervals("10.0.0.0/25"),
            "B": intervals("10.0.0.0/24"),
            "E": (),
        }
        for expression in ("A-B", "A-A", "E^A", "E-A"):
            self.assertEqual(sets.evaluate(expression, variables), [])
        self.assertEqual(tuple(sets.evaluate("E v A", variables)), variables["A"])
        self.assertEqual(tuple(sets.evaluate("A-E", variables)), variables["A"])

    def test_invalid_syntax_and_unknown_names(self):
        for expression in (
            "",
            " ",
            "()",
            "A v",
            "v A",
            "A B",
            "A(B)",
            "(A",
            "A)",
            "A+ B",
            "a",
            "A V B",
            "A^^B",
            "A--B",
            "A= B",
            "Z",
            "D ^ Z",
            "__import__('os')",
            "A/../../B",
        ):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                sets.evaluate(expression, self.variables)

    def test_deep_parentheses_do_not_use_recursion(self):
        self.assertEqual(
            tuple(sets.evaluate("(" * 2000 + "A" + ")" * 2000, self.variables)),
            self.variables["A"],
        )

    def test_randomized_expressions_against_python_sets(self):
        rng = random.Random(42)
        for _ in range(150):
            raw = {name: {i for i in range(30) if rng.randrange(2)} for name in "ABCD"}
            variables = {
                name: tuple(batch.merge([batch.Interval(4, i, i) for i in values]))
                for name, values in raw.items()
            }
            actual = sets.evaluate("Av(B^C)-D", variables)
            addresses = {n for item in actual for n in range(item.start, item.end + 1)}
            self.assertEqual(addresses, raw["A"] | ((raw["B"] & raw["C"]) - raw["D"]))


class SetSessionTests(unittest.TestCase):
    def setUp(self):
        self.session = sets.SetSession()
        self.session.variables["A"] = intervals("10.0.0.0/24\n::/0")
        self.output = io.StringIO()
        self.capture = redirect_stdout(self.output)
        self.capture.__enter__()
        self.addCleanup(self.capture.__exit__, None, None, None)

    def test_snapshots_and_failed_assignments(self):
        original = self.session.variables["A"]
        self.session.run("let", "E = A")
        self.session.run("let", "A=A-A")
        self.assertEqual(self.session.variables["A"], ())
        self.assertEqual(self.session.variables["E"], original)
        for arguments in ("E = MISSING", "E = E v", "1a = E", "A! = E"):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                self.session.run("let", arguments)
        self.assertEqual(self.session.variables["E"], original)
        self.session.run("del", "A")
        self.assertEqual(self.session.variables["E"], original)

    def test_custom_names_in_expressions_management_and_completion(self):
        original = self.session.variables["A"]
        for name in ("office", "Office2", "办公网", "_backup", "dev", "v", "AvA"):
            self.session.run("let", f"{name}=A")
            self.assertEqual(self.session.variables[name], original)
            self.assertEqual(tuple(sets.evaluate(name, self.session.variables)), original)
            self.session.run("show", name)
        self.session.run("let", "结果 = (office v (办公网 ^ _backup)) - dev")
        self.assertEqual(self.session.variables["结果"], ())
        self.assertEqual(sets.evaluate("v - v", self.session.variables), [])
        self.assertEqual(sets.evaluate("Office2-office", self.session.variables), [])
        completer = batch.CommandCompleter(self.session.variables)
        for text, expected in (
            ("calc off", "office"),
            ("let 结果=办", "办公网"),
            ("show _b", "_backup"),
            ("del de", "dev"),
        ):
            completions = list(completer.get_completions(Document(text), CompleteEvent()))
            self.assertEqual([c.text for c in completions], [expected])
        self.session.run("del", "office")
        with self.assertRaises(ValueError):
            sets.evaluate("office", self.session.variables)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "input.txt"
            path.write_text("::1", encoding="utf-8")
            self.session.run("let", f'导入2 "{path}"')
            self.assertEqual(self.session.variables["导入2"], intervals("::1"))
            with patch.object(sets.Path, "cwd", return_value=Path(temp)):
                self.session.run("calc", "导入2")
            self.assertEqual(len(list(Path(temp).glob("导入2_*.csv"))), 1)

    def test_file_import_is_strict_and_empty_file_is_valid(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "中文 data.txt"
            path.write_text("10.0.0.1\nbad input", encoding="utf-8-sig")
            original = self.session.variables["A"]
            with patch.object(batch, "ask", return_value="c"):
                self.session.run("let", f'A "{path}"')
            self.assertEqual(self.session.variables["A"], original)
            self.assertIn("第 2 行", self.output.getvalue())
            path.write_text("10.0.0.0/25\n10.0.0.128/25\n::/0", encoding="utf-8-sig")
            self.session.run("let", f'A "{path}"')
            self.assertEqual(self.session.variables["A"], original)
            path.write_text("# 空集合\n", encoding="utf-8-sig")
            self.session.run("let", f'A "{path}"')
            self.assertEqual(self.session.variables["A"], ())
            with patch.object(batch, "ask", return_value="c"):
                self.session.run("let", f'Z "{path.parent / "missing.txt"}"')
            self.assertNotIn("Z", self.session.variables)

    def test_editor_retry_cancel_and_interrupt_preserve_previous_value(self):
        original = self.session.variables["A"]
        paths = []

        def edit(path):
            paths.append(path)
            path.write_text("bad" if len(paths) == 1 else "::1", encoding="utf-8")

        with (
            patch.object(batch, "open_editor", side_effect=edit),
            patch.object(batch, "ask", side_effect=["", "e", ""]),
        ):
            self.session.run("let", "A")
        self.assertEqual(paths[0], paths[1])
        self.assertEqual(self.session.variables["A"], intervals("::1"))
        for reply in ("c", KeyboardInterrupt(), EOFError()):
            self.session.variables["A"] = original
            with (
                patch.object(batch, "open_editor"),
                patch.object(batch, "ask", side_effect=[reply]),
            ):
                if isinstance(reply, BaseException):
                    with self.assertRaises(type(reply)):
                        self.session.run("let", "A")
                else:
                    self.session.run("let", "A")
            self.assertEqual(self.session.variables["A"], original)

    def test_csv_round_trip_preserves_exact_ranges_and_empty_sets(self):
        expected = intervals("10.0.0.3-10\n2001:db8::1-2001:db8::a\n::/0")
        self.session.variables["B"] = expected
        self.session.variables["E"] = ()
        with tempfile.TemporaryDirectory() as temp:
            with patch.object(sets.Path, "cwd", return_value=Path(temp)):
                self.session.run("calc", "B")
            # 兼容以前导出的空集合表格，新版 calc 不再生成此类文件。
            with (Path(temp) / "E_legacy.csv").open(
                "w", encoding="utf-8-sig", newline=""
            ) as stream:
                batch.write_csv_stream(stream, batch.FIELDS, [{"说明": "汇总：空集合"}])
            for name in ("B", "E"):
                path = next(Path(temp).glob(f"{name}_*.csv"))
                self.session.run("let", f'A "{path}"')
                self.assertEqual(self.session.variables["A"], self.session.variables[name])

    def test_batch_csv_import_skips_warning_and_summary_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "批量结果.CSV"
            for operation, text in (
                ("query", "10.0.0.3-10\n::1\ninvalid"),
                ("union", "10.0.0.3-10\n::1\ninvalid"),
                ("intersect", "[A]\n10.0.0.0/24\n[B]\n10.0.0.3-10"),
                ("diff", "[A]\n10.0.0.0/24\n[B]\n10.0.0.3-10"),
            ):
                with self.subTest(operation=operation):
                    entries, warnings = batch.parse_document(text, operation)
                    expected, _ = batch.calculate(entries, operation)
                    if path.exists():
                        path.unlink()
                    batch.export(path, entries, warnings, operation)
                    self.session.run("let", f'A "{path}"')
                    self.assertEqual(self.session.variables["A"], tuple(expected))

    def test_invalid_csv_preserves_previous_value(self):
        original = self.session.variables["A"]
        for text in (
            "CIDR\n10.0.0.0/24\n",
            "起始IP,终止IP\n10.0.0.1,\n",
            "起始IP,终止IP\n10.0.0.1,::1\n",
            "起始IP,终止IP\n10.0.0.10,10.0.0.1\n",
            "起始IP,终止IP\n10.0.0.1,10.0.0.2,extra\n",
            '起始IP,终止IP\n"10.0.0.1,10.0.0.2\n',
            "起始IP,终止IP,CIDR\n,,10.0.0.0/24\n",
        ):
            with self.subTest(text=text), tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / "invalid.csv"
                path.write_text(text, encoding="utf-8-sig")
                with patch.object(batch, "ask", return_value="c"):
                    self.session.run("let", f'A "{path}"')
                self.assertEqual(self.session.variables["A"], original)

    def test_vars_show_del_and_validation(self):
        self.session.run("vars", "")
        self.session.run("show", "A")
        self.assertIn("2^128", self.output.getvalue())
        self.assertIn("10.0.0.0/24", self.output.getvalue())
        for command, arguments in (
            ("vars", "A"),
            ("show", ""),
            ("show", "Z"),
            ("del", "A B"),
        ):
            with self.assertRaises(ValueError):
                self.session.run(command, arguments)
        self.session.run("del", "A")
        self.session.run("vars", "")
        self.assertIn("尚未定义", self.output.getvalue())

    def test_export_names_content_empty_and_collision(self):
        self.session.run("let", "E=A-A")
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(sets.Path, "cwd", return_value=Path(temp)),
            patch.object(sets, "datetime") as clock,
        ):
            clock.now.return_value = datetime(2026, 10, 29, 20, 30, 15, tzinfo=UTC)
            stamp = clock.now.return_value.astimezone().strftime("%Y%m%d_%H%M%S")
            self.session.run("calc", " A v (E ^ A) - E ")
            path = Path(temp) / f"A_v_(E^A)-E_{stamp}.csv"
            self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf"))
            with path.open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(list(rows[0]), list(batch.FIELDS))
            self.assertEqual(rows[0]["CIDR"], "10.0.0.0/24")
            self.assertEqual(rows[1]["总数"], "2^128")
            self.assertIn("表达式： A v (E ^ A) - E ", rows[-1]["说明"])
            before = path.read_bytes()
            with self.assertRaises(FileExistsError):
                self.session.run("calc", "Av(E^A)-E")
            self.assertEqual(path.read_bytes(), before)
            for expression in ("E", "A-A", "A ^ E"):
                with self.subTest(expression=expression):
                    self.output.seek(0)
                    self.output.truncate()
                    self.session.run("calc", expression)
                    self.assertEqual(self.output.getvalue(), "结果为空集\n")
            with self.assertRaises(ValueError):
                self.session.run("calc", "Z")
            with self.assertRaises(ValueError):
                self.session.run("calc", "E ^ Z")
            self.assertEqual(len(list(Path(temp).glob("*.csv"))), 1)

    def test_long_file_names(self):
        a = "A" + "vA" * 100
        b = a + "vA"
        self.assertLessEqual(len(sets.expression_stem(a)), 120)
        self.assertNotEqual(sets.expression_stem(a), sets.expression_stem(b))

    def test_union_filename_preserves_variable_names(self):
        for expression, expected in (
            ("ads-(ads v bbb)", "ads-(ads_v_bbb)"),
            ("Av(B^C)-D", "A_v_(B^C)-D"),
            ("dev v ipv6", "dev_v_ipv6"),
            ("v v v", "v_v_v"),
            ("AvB", "AvB"),
        ):
            with self.subTest(expression=expression):
                self.assertEqual(sets.expression_stem(expression, {"AvB": (), "v": ()}), expected)

    def test_completion_tracks_current_variables(self):
        completer = batch.CommandCompleter(self.session.variables)
        self.session.run("let", "AA=A")
        for text in ("calc (A", "let E = AvA", "show A", "del A"):
            completions = list(completer.get_completions(Document(text), CompleteEvent()))
            self.assertEqual([c.text for c in completions], ["A", "AA"])
        self.session.run("del", "AA")
        self.assertEqual(
            [c.text for c in completer.get_completions(Document("calc "), CompleteEvent())],
            ["A"],
        )

    def test_import_path_completion_including_empty_path(self):
        completer = batch.CommandCompleter()
        for text, expected in (
            ("let A ", ""),
            ("LET AA D:\\data", "D:\\data"),
            ("let office ", ""),
            ("let 办公网2 ", ""),
        ):
            with patch.object(batch, "PathCompleter") as paths:
                paths.return_value.get_completions.return_value = []
                list(completer.get_completions(Document(text), CompleteEvent()))
                document = paths.return_value.get_completions.call_args.args[0]
                self.assertEqual(document.text, expected)

    def test_path_completion_scans_current_directory_and_handles_quotes(self):
        completer = batch.CommandCompleter()
        with tempfile.TemporaryDirectory() as temp, chdir(temp):
            for name in ("source.txt", "result file.CSV", "ignored.py"):
                Path(name).touch()
            Path("nested").mkdir()
            candidates = list(completer.get_completions(Document("let A "), CompleteEvent()))
            self.assertEqual(
                {c.text for c in candidates},
                {"source.txt", "result file.CSV", "nested"},
            )
            for text in ('let A "res', 'let A "res"', "let A res"):
                with self.subTest(text=text):
                    (completion,) = completer.get_completions(Document(text), CompleteEvent())
                    completed = text[: len(text) + completion.start_position] + completion.text
                    self.assertEqual(
                        completed,
                        'let A "result file.CSV"'
                        if text.endswith('"')
                        else ('let A "result file.CSV' if '"' in text else "let A result file.CSV"),
                    )

    def test_main_dispatches_commands_and_discards_variables_on_exit(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source.txt"
            source.write_text("10.0.0.0/24", encoding="utf-8")
            with (
                patch.object(calc, "clear_screen"),
                patch.object(calc.sys.stdin, "isatty", return_value=False),
                patch.object(sets.Path, "cwd", return_value=Path(temp)),
                patch(
                    "builtins.input",
                    side_effect=[
                        f'LET A "{source}"',
                        "let E = A-A",
                        "CALC E",
                        "vars",
                        "show A",
                        "del A",
                        "calc A",
                        "q",
                    ],
                ),
            ):
                calc.main()
            self.assertEqual(len(list(Path(temp).glob("*.csv"))), 0)
            self.assertIn("结果为空集", self.output.getvalue())
            self.assertIn("集合操作失败", self.output.getvalue())
            with (
                patch.object(calc, "clear_screen"),
                patch.object(calc.sys.stdin, "isatty", return_value=False),
                patch("builtins.input", side_effect=["show E", "q"]),
            ):
                calc.main()
            self.assertIn("未定义集合 E", self.output.getvalue())


if __name__ == "__main__":
    unittest.main()
