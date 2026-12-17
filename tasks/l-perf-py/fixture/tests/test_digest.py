import sys
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from digest import Config, build_report  # noqa: E402
from digest.dedup import Deduper  # noqa: E402
from digest.events import parse_line  # noqa: E402
from digest.geo import region_for  # noqa: E402
from digest.routes import normalize  # noqa: E402

DATA = Path(__file__).parent / "data"


class ParseTest(unittest.TestCase):
    def test_valid_line(self):
        ev = parse_line('{"id":"a1","ts":"2026-03-14T10:22:31.123Z","user":"u1","ip":"5.8.0.1","path":"/cart",'
                        '"status":200,"ms":12,"ua":"curl/8.5.0"}')
        self.assertEqual(ev.ts, datetime(2026, 3, 14, 10, 22, 31, 123000))
        self.assertEqual(ev.method, "GET")
        self.assertEqual(ev.ms, 12.0)

    def test_malformed_lines(self):
        for line in ['{"id":"a1"', '[]', '{"id":"a1","ts":"yesterday","user":"u1","path":"/","status":200,"ms":1}',
                     '{"id":"a1","ts":"2026-03-14T10:22:31.123Z","user":"u1","path":"/","status":true,"ms":1}',
                     '{"id":"","ts":"2026-03-14T10:22:31.123Z","user":"u1","path":"/","status":200,"ms":1}']:
            self.assertIsNone(parse_line(line), line)


class EnrichTest(unittest.TestCase):
    def test_override_wins_over_provider_block(self):
        self.assertEqual(region_for("14.235.209.10"), "office-almaty")
        self.assertEqual(region_for("1.1.1.1"), "unknown")
        self.assertEqual(region_for("not-an-ip"), "unknown")

    def test_routes(self):
        self.assertEqual(normalize("/products/123?ref=mail"), "/products/:id")
        self.assertEqual(normalize("/categories/sale/"), "/categories/:slug")
        self.assertEqual(normalize("/wp-login.php"), "(other)")

    def test_dedup_window(self):
        d = Deduper(3)
        self.assertEqual([d.seen(i) for i in "abca"], [False, False, False, True])


class ReportTest(unittest.TestCase):
    def test_small_day_matches_golden(self):
        lines = (DATA / "small.jsonl").read_text().splitlines()
        self.assertEqual(build_report(lines, Config(dedup_window=50)), (DATA / "small_report.txt").read_text())


if __name__ == "__main__":
    unittest.main()
