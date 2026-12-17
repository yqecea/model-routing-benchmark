"""Root cause: firmware-4 timestamps lose their offset (parse.py and corrections.py), so the repeated autumn
hour is read as the first pass. The crash in report.py is only where it shows."""
import io
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from timecards import Event, Punch, apply_corrections, parse_timestamp, read_punches, week_report
from timecards.corrections import read_corrections
from timecards.parse import read_rows
from timecards.rules import night_minutes

UTC = timezone.utc
SAMPLE = Path.cwd() / "samples" / "punches-w43.csv"
HEAD = "seq,badge,name,event,timestamp,terminal\n"


def rep(text, week="2026-W43"):
    return {r.name: r for r in week_report(read_rows(io.StringIO(HEAD + text)), week)}


class Hidden(unittest.TestCase):
    def test_offset_is_honoured_in_repeated_hour(self):
        self.assertEqual(parse_timestamp("2026-10-25T02:20:00+01:00"), datetime(2026, 10, 25, 1, 20, tzinfo=UTC))
        self.assertEqual(parse_timestamp("2026-10-25T02:40:00+02:00"), datetime(2026, 10, 25, 0, 40, tzinfo=UTC))

    def test_offset_honoured_everywhere(self):
        self.assertEqual(parse_timestamp("2026-07-01T08:30:00+00:00"), datetime(2026, 7, 1, 8, 30, tzinfo=UTC))
        self.assertEqual(parse_timestamp("2026-03-29T03:30:00+02:00") - parse_timestamp("2026-03-29T01:30:00+01:00"),
                         timedelta(hours=1))

    def test_old_terminals_unchanged(self):
        self.assertEqual(parse_timestamp("2026-10-24 22:00"), datetime(2026, 10, 24, 20, 0, tzinfo=UTC))
        self.assertEqual(parse_timestamp("2026-10-26 06:00"), datetime(2026, 10, 26, 5, 0, tzinfo=UTC))

    def test_sample_report_runs(self):
        r = subprocess.run([sys.executable, "-m", "timecards", "report", "--week", "2026-W43", str(SAMPLE)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-300:])
        self.assertIn("Dana Wolf", r.stdout)

    def test_dana_short_task_is_forty_minutes(self):
        reports = {r.name: r for r in week_report(read_punches(SAMPLE), "2026-W43")}
        sunday = [d for d in reports["Dana Wolf"].days.values() if d.day.day == 25]
        self.assertEqual([d.worked for d in sunday], [40])

    def test_bob_night_shift_over_the_change(self):
        reports = {r.name: r for r in week_report(read_punches(SAMPLE), "2026-W43")}
        bob = reports["Bob Novak"]
        self.assertEqual((bob.worked, bob.breaks, bob.night), (330, 0, 270))

    def test_week_totals_for_everyone(self):
        reports = {r.name: (r.worked, r.night) for r in week_report(read_punches(SAMPLE), "2026-W43")}
        # Dana: 3 x 8:45 (-30 break) + Sat 22:30-02:10 CEST (3:40, night from 23:00 = 3:10) + 0:40 at night
        self.assertEqual(reports["Dana Wolf"], (3 * 495 + 220 + 40, 190 + 40))
        self.assertEqual(reports["Emil Brandt"], (5 * (495 - 30), 0))

    def test_correction_with_offset_in_repeated_hour(self):
        text = ("1,B-9,Uwe,in,2026-10-25T01:50:00+02:00,T4\n2,B-9,Uwe,out,2026-10-25T02:05:00+02:00,T4\n")
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "fix.jsonl"
            f.write_text(json.dumps({"seq": 2, "badge": "B-9", "event": "out", "at": "2026-10-25T02:10:00+01:00",
                                     "reason": "clocked out at the wrong terminal"}) + "\n")
            punches = apply_corrections(read_rows(io.StringIO(HEAD + text)), read_corrections(f))
        self.assertEqual(punches[1].at, datetime(2026, 10, 25, 1, 10, tzinfo=UTC))
        (r,) = week_report(punches, "2026-W43")
        self.assertEqual(r.worked, 80)

    def test_real_data_error_still_refused(self):
        with self.assertRaises(ValueError):
            rep("1,B-5,Lea,in,2026-10-21T12:00:00+02:00,T4\n2,B-5,Lea,out,2026-10-21T11:00:00+02:00,T4\n")
        with self.assertRaises(ValueError):
            rep("1,B-5,Lea,in,2026-10-25T02:20:00+01:00,T4\n2,B-5,Lea,out,2026-10-25T02:40:00+02:00,T4\n")

    def test_night_window_over_the_change(self):
        start, end = parse_timestamp("2026-10-24T22:00:00+02:00"), parse_timestamp("2026-10-25T07:00:00+01:00")
        self.assertEqual(night_minutes(start, end), 8 * 60)


if __name__ == "__main__":
    unittest.main()
