import io
import json
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path

from logstat import parse_line, summarize, top_messages
from logstat.cli import main, parse_since

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "app.log"


class ParseTest(unittest.TestCase):
    def test_parses_record(self):
        e = parse_line("2026-03-01T10:00:00Z ERROR payment failed: card declined")
        self.assertEqual(e.level, "ERROR")
        self.assertEqual(e.message, "payment failed: card declined")
        self.assertEqual(e.ts, datetime(2026, 3, 1, 10, tzinfo=timezone.utc))

    def test_timestamp_without_z(self):
        self.assertIsNotNone(parse_line("2026-03-01T10:00:00 INFO ok"))

    def test_level_case_insensitive(self):
        for lvl in ("error", "Error", "ERROR"):
            self.assertEqual(parse_line(f"2026-03-01T10:00:00Z {lvl} x").level, "ERROR")

    def test_not_a_record(self):
        self.assertIsNone(parse_line("Traceback (most recent call last):"))
        self.assertIsNone(parse_line("2026-03-01T10:00:00Z NOTICE hi"))


class SummaryTest(unittest.TestCase):
    def test_blank_lines_ignored_and_malformed_counted(self):
        counts, _ = summarize(["", "   ", "garbage line here", "2026-03-01T10:00:00Z INFO ok"])
        self.assertEqual(counts["malformed"], 1)
        self.assertEqual(counts["INFO"], 1)

    def test_since_filters(self):
        lines = ["2026-03-01T10:00:00Z INFO old", "2026-03-01T12:00:00Z INFO new"]
        counts, _ = summarize(lines, since=datetime(2026, 3, 1, 11, tzinfo=timezone.utc))
        self.assertEqual(counts["INFO"], 1)

    def test_top_messages(self):
        _, entries = summarize(["2026-03-01T10:00:00Z ERROR a"] * 3 + ["2026-03-01T10:00:01Z ERROR b"])
        self.assertEqual(top_messages(entries, 1), [("a", 3)])


class CliTest(unittest.TestCase):
    def run_cli(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main([str(SAMPLE), *args]), 0)
        return buf.getvalue()

    def test_since_relative(self):
        now = datetime(2026, 3, 1, 12, tzinfo=timezone.utc)
        self.assertEqual(parse_since("2h", now), datetime(2026, 3, 1, 10, tzinfo=timezone.utc))
        self.assertEqual(parse_since("30m", now), datetime(2026, 3, 1, 11, 30, tzinfo=timezone.utc))

    def test_text_output(self):
        self.assertIn("malformed=0", self.run_cli())

    def test_json_matches_text(self):
        counts = json.loads(self.run_cli("--json"))["counts"]
        text = self.run_cli().splitlines()[0]
        self.assertEqual(text, " ".join(f"{k.lower()}={v}" for k, v in counts.items()))

    def test_top_option(self):
        self.assertEqual(len(self.run_cli("--top", "2").splitlines()), 3)


if __name__ == "__main__":
    unittest.main()
