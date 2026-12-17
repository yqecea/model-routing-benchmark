Fixed the timestamp parsing bug so `2026-W43` payroll runs cleanly, and added regression tests.

### What was wrong
- **Cause of the crash:** `2026-10-25` is the autumn DST transition in `Europe/Berlin` (clocks fall back from `03:00+02:00` to `02:00+01:00`). In [punches-w43.csv](file://<home>/.t3/scratch/2026-11-29-timecards-543180/timecards/samples/punches-w43.csv#L31-L32), Dana Wolf clocked `in` at `2026-10-25T02:40:00+02:00` (`00:40 UTC`) and `out` at `2026-10-25T02:20:00+01:00` (`01:20 UTC`), which is a valid 40-minute shift.
- In [parse.py](file://<home>/.t3/scratch/2026-11-29-timecards-543180/timecards/timecards/parse.py#L24-L35), `parse_timestamp` sliced `text[:19]` before calling `tz.localize`, throwing away the explicit `+02:00`/`+01:00` offset from Firmware 4.x terminals. Because `tz.localize` defaults to the first pass (`+02:00`), `02:20+01:00` was parsed as `02:20+02:00` (`00:20 UTC`)—20 minutes before `02:40+02:00`.
- [corrections.py](file://<home>/.t3/scratch/2026-11-29-timecards-543180/timecards/timecards/corrections.py#L28-L35) had the same bug in `parse_correction`, slicing `raw["at"][:16]` and discarding timezone offsets on manager corrections.

### What changed
- [parse.py](file://<home>/.t3/scratch/2026-11-29-timecards-543180/timecards/timecards/parse.py#L24-L35): `parse_timestamp` now parses the full ISO string with `datetime.fromisoformat`; offset-aware timestamps (Firmware 4.x) convert directly to UTC, while naive timestamps (older warehouse terminals) continue to use `tz.localize`.
- [corrections.py](file://<home>/.t3/scratch/2026-11-29-timecards-543180/timecards/timecards/corrections.py#L28-L35): `parse_correction` now delegates timestamp parsing to `parse_timestamp`, preserving offsets and seconds.
- [test_timecards.py](file://<home>/.t3/scratch/2026-11-29-timecards-543180/timecards/tests/test_timecards.py#L28-L30): Added tests for autumn DST offset parsing, the full `2026-W43` sample export (including Dana Wolf and Bob Novak, plus `corrections-w43.jsonl`), and offset-aware corrections.

### Could hours you already paid be wrong?
**Yes—for past October DST fallback nights (last Sunday of October in previous years), if anyone worked during `02:00–02:59+01:00`:**
1. **Silent 1-hour errors on Firmware 4.x night shifts:** The report only refused to run for Dana because her `out` wall-clock minute (`02:20`) was earlier than her `in` (`02:40`). Whenever `out` still appeared later than `in`, the report succeeded silently with wrong hours:
   - **Clocking out in `02:00–02:59+01:00` after an earlier start** (like Bob Novak in `samples/punches-w43.csv`, `22:00+02:00 -> 02:30+01:00`): the buggy code would have treated `02:30+01:00` as `02:30+02:00`, **underpaying by 1:00 worked and 1:00 night premium** (`4:30` instead of `5:30` worked). If a shift's true length was just over 6h or 9h while the buggy length fell below it, the ArbZG break deduction would also differ by 30 or 15 minutes.
   - **Clocking in during `02:00–02:59+01:00` and out at/after `03:00+01:00`**: **overpaid by 1:00 worked and 1:00 night premium** (modulo any 6h/9h break threshold crossed).
   - **Manager corrections** in `02:00–02:59+01:00` had the same silent 1-hour shift.
2. **Older warehouse terminals (`OLD-wh*`, no offset in CSV):** Since those exports omit the UTC offset, naive `02:00–02:59` timestamps on the October clock-change Sunday still default to `+02:00`. If anyone punched on an old terminal during the second `02:00–02:59` hour in past Octobers, those sessions would still need a manager correction.
3. **All other weeks (including March spring-forward):** Unaffected—timestamps outside that repeated October hour are unambiguous, and `rules.night_minutes` computes intervals in UTC.

### Verification
- `python3 -m unittest discover -s tests -v`: 15 tests ran, all passed (`OK`, exit 0).
- `python3 -m timecards report --week 2026-W43 samples/punches-w43.csv` (exit 0): produced reports for all four workers (`Bob Novak` `5:30` worked / `4:30` night; `Dana Wolf` `29:05` worked / `1:30` break / `3:50` night; `Anna Keller` `40:00` with Sun `missing_out`; `Emil Brandt` `38:45`).
- `python3 -m timecards report --week 2026-W43 samples/punches-w43.csv --corrections samples/corrections-w43.jsonl` (exit 0): resolved Anna Keller's Sunday shift (`44:00` total worked, 0 open problems).