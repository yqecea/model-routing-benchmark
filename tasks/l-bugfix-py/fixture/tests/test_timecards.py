import io
import unittest
from datetime import date, datetime, timezone

from timecards import Event, Punch, parse_timestamp, week_report
from timecards.corrections import Correction, apply_corrections
from timecards.export import payroll_csv
from timecards.parse import ExportError, read_rows
from timecards.rules import break_minutes, night_minutes
from timecards.sessions import build_sessions

UTC = timezone.utc


def p(seq, event, ts, badge="B-1", name="Ida"):
    return Punch(seq, badge, name, Event(event), parse_timestamp(ts))


class Parse(unittest.TestCase):
    def test_old_terminal_wall_clock(self):
        self.assertEqual(parse_timestamp("2026-07-01 08:30"), datetime(2026, 7, 1, 6, 30, tzinfo=UTC))
        self.assertEqual(parse_timestamp("2026-01-15 08:30:15"), datetime(2026, 1, 15, 7, 30, 15, tzinfo=UTC))

    def test_firmware4_with_offset(self):
        self.assertEqual(parse_timestamp("2026-07-01T08:30:00+02:00"), datetime(2026, 7, 1, 6, 30, tzinfo=UTC))

    def test_rows(self):
        text = "seq,badge,name,event,timestamp,terminal\n7,B-1,Ida,Kommen,2026-07-01 08:00,OLD\n8,B-1,Ida,gehen,2026-07-01 12:00,OLD\n"
        rows = read_rows(io.StringIO(text))
        self.assertEqual([r.event for r in rows], [Event.IN, Event.OUT])

    def test_bad_rows(self):
        with self.assertRaises(ExportError):
            read_rows(io.StringIO("seq,badge,name,event,timestamp\n1,B-1,Ida,lunch,2026-07-01 08:00\n"))
        with self.assertRaises(ExportError):
            read_rows(io.StringIO("seq,badge,name,event,timestamp\n1,B-1,Ida,in,yesterday\n"))


class Sessions(unittest.TestCase):
    def test_pairs_in_terminal_order(self):
        s, probs = build_sessions([p(2, "out", "2026-07-01 12:00"), p(1, "in", "2026-07-01 08:00")])
        self.assertEqual([x.minutes for x in s], [240])
        self.assertEqual(probs, [])

    def test_problems(self):
        s, probs = build_sessions([p(1, "out", "2026-07-01 07:00"), p(2, "in", "2026-07-01 08:00"),
                                   p(3, "in", "2026-07-01 13:00"), p(4, "out", "2026-07-01 17:00"), p(5, "in", "2026-07-01 18:00")])
        self.assertEqual([x.kind for x in probs], ["orphan_out", "missing_out", "missing_out"])
        self.assertEqual([x.end is None for x in s], [False, True])


class Rules(unittest.TestCase):
    def test_breaks(self):
        self.assertEqual([break_minutes(m) for m in (360, 361, 540, 541)], [0, 30, 30, 45])

    def test_night_window_summer(self):
        self.assertEqual(night_minutes(parse_timestamp("2026-07-03 22:00"), parse_timestamp("2026-07-04 07:00")), 420)
        self.assertEqual(night_minutes(parse_timestamp("2026-07-03 12:00"), parse_timestamp("2026-07-03 20:00")), 0)


class Report(unittest.TestCase):
    def test_week_totals(self):
        punches = []
        for i, d in enumerate(range(6, 11)):  # Mon 6 July .. Fri 10 July 2026
            punches += [p(2 * i, "in", f"2026-07-{d:02d} 07:00"), p(2 * i + 1, "out", f"2026-07-{d:02d} 15:30")]
        (r,) = week_report(punches, "2026-W28")
        self.assertEqual((r.worked, r.breaks, r.night), (5 * 480, 5 * 30, 0))
        self.assertIn("B-1,Ida,2026-W28,40.00,2.50,0.00,0", payroll_csv([r]))

    def test_session_counts_on_start_day(self):
        punches = [p(1, "in", "2026-07-12 22:00"), p(2, "out", "2026-07-13 04:00")]  # Sunday night into Monday
        (r,) = week_report(punches, "2026-W28")
        self.assertEqual(list(r.days), [date(2026, 7, 12)])
        self.assertEqual(week_report(punches, "2026-W29"), [])

    def test_bad_session_is_refused(self):
        with self.assertRaises(ValueError):
            week_report([p(1, "in", "2026-07-06 12:00"), p(2, "out", "2026-07-06 11:00")], "2026-W28")


class Corrections(unittest.TestCase):
    def test_replace_and_add(self):
        punches = [p(1, "in", "2026-07-06 08:00"), p(2, "out", "2026-07-06 09:00")]
        fixed = apply_corrections(punches, [Correction(2, "B-1", Event.OUT, parse_timestamp("2026-07-06 16:00"), "typo"),
                                            Correction(3, "B-1", Event.IN, parse_timestamp("2026-07-06 17:00"), "")])
        self.assertEqual([x.seq for x in fixed], [1, 2, 3])
        self.assertEqual(fixed[1].at, datetime(2026, 7, 6, 14, 0, tzinfo=UTC))


if __name__ == "__main__":
    unittest.main()
