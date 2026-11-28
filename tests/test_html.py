"""对照 CLI 验证 Web 原生模块；需要 CLI 环境与 Node.js，在仓库根目录运行。"""

import ipaddress
import json
import random
import subprocess
import unittest
from pathlib import Path

from ip_calc import batch, calc

RUNNER = Path(__file__).with_name("js_core.mjs")


def js_rows(inputs: list[str]) -> list[dict]:
    result = subprocess.run(
        ["node", str(RUNNER), "rows"],
        input=json.dumps(inputs),
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=True,
    )
    return json.loads(result.stdout)


class WebParityTests(unittest.TestCase):
    def test_rows_match_python_for_ipv4_and_ipv6(self) -> None:
        inputs = [
            "0.0.0.0/0",
            "10.1.1.1/24",
            "10.1.1.1 0.0.0.255 inv",
            "10.1.1.2-10.1.1.5",
            "10.1.1.4-5",
            "::/0",
            "::ffff:192.0.2.1/128",
            "2001:db8::/64",
            "2001:db8::1-2001:db8::ffff",
            "ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff/128",
        ]
        rng = random.Random(17)
        for version in (4, 6):
            cls = ipaddress.IPv4Address if version == 4 else ipaddress.IPv6Address
            for _ in range(150):
                bits = 32 if version == 4 else 128
                start, end = sorted((rng.getrandbits(bits), rng.getrandbits(bits)))
                inputs.append(f"{cls(start)}-{cls(end)}")
        actual = js_rows(inputs)
        for text, result in zip(inputs, actual, strict=True):
            with self.subTest(text=text):
                parsed = calc.parse_query(text)
                if isinstance(parsed, calc.ParsedRange):
                    start, end = parsed.start, parsed.end
                else:
                    start, end = (
                        parsed.network.network_address,
                        parsed.network.broadcast_address,
                    )
                expected = batch.result_row(batch.Interval(start.version, int(start), int(end)))
                self.assertEqual(result, {"row": expected})

    def test_rejects_invalid_addresses(self) -> None:
        invalid = [
            "10.1.1.01",
            "1.2.3.4/33",
            "2001:db8::/129",
            "1.2.3.4/0.0.0.255",
            "1.2.3.4 255.0.255.0",
            "::1%eth0",
            "1.1.1.2-1.1.1.1",
            "2001:::1",
            "1.1.1.1-2001:db8::1",
            "1.2.3.4 255.255.255.0 typo",
        ]
        for text, result in zip(invalid, js_rows(invalid), strict=True):
            with self.subTest(text=text):
                self.assertIn("error", result)

    def test_random_set_operations_against_python(self) -> None:
        rng = random.Random(21)
        cases = []
        expected = []
        for _ in range(120):
            groups = []
            for _ in range(2):
                group = []
                for _ in range(rng.randint(0, 12)):
                    version = rng.choice((4, 6))
                    start, end = sorted((rng.randrange(256), rng.randrange(256)))
                    group.append(batch.Interval(version, start, end))
                groups.append(batch.merge(group))
            a, b = groups
            cases.append(
                [
                    [{"v": i.version, "start": str(i.start), "end": str(i.end)} for i in group]
                    for group in groups
                ]
            )
            operations = (
                batch.merge(a + b),
                batch.subtract(a, b),
                batch.subtract(a, batch.subtract(a, b)),
            )
            expected.append(
                [
                    [{"v": i.version, "start": str(i.start), "end": str(i.end)} for i in result]
                    for result in operations
                ]
            )
        result = subprocess.run(
            ["node", str(RUNNER), "sets"],
            input=json.dumps(cases),
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=True,
        )
        self.assertEqual(json.loads(result.stdout), expected)


if __name__ == "__main__":
    unittest.main()
