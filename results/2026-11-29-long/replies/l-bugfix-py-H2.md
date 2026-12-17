Fixed the timestamp parsing bug so `2026-W43` payroll runs cleanly, and added regression tests covering DST transitions and corrections.

### What was wrong
- [parse_timestamp](file://<home>/.t3/scratch/2026-11-29-timecards-487b81/timecards/timecards/parse.py#L24-L33) previously sliced `text[:19]` before calling `datetime.fromisoformat(...)` and `tz.localize(...)`. That threw away the explicit UTC offset (`+02:00` / `+01:00`) written by Firmware 4.x terminals and forced every timestamp through `tz.localize()`, which always picks the first pass (`fold=0`, `+02:00`) during Berlin's repeated `02:00–02:59` autumn DST fall-back hour.
- On `2026-10-25`, Dana Wolf (`B-017`) clocked in during the first pass (`2026-10-25T02:40:00+02:00`, `00:40 UTC`) and out during the second pass (`2026-10-25T02:20:00+01:00`, `01:20 UTC`, a 40-minute session). Dropping `+01:00` turned her clock-out into `00:20 UTC`, 20 minutes before her clock-in, triggering the `ValueError`.
- [parse_correction](file://<home>/.t3/scratch/2026-11-29-timecards-487b81/timecards/timecards/corrections.py#L27-L34) had the same bug: it sliced `raw["at"][:16]` and called `tz.localize(...)`, discarding both the UTC offset and seconds.

### Changes made
- [parse.py](file://<home>/.t3/scratch/2026-11-29-timecards-487b81/timecards/timecards/parse.py#L24-L33): `parse_timestamp` now parses the full ISO timestamp; aware timestamps (Firmware 4.x) are converted directly with `.astimezone(tz.UTC)`, while naive timestamps (old warehouse terminals) still use `tz.localize(dt)`.
- [corrections.py](file://<home>/.t3/scratch/2026-11-29-timecards-487b81/timecards/timecards/corrections.py#L27-L34): `parse_correction` now delegates timestamp parsing to `parse_timestamp` so offsets and seconds are preserved.
- [test_timecards.py](file://<home>/.t3/scratch/2026-11-29-timecards-487b81/timecards/tests/test_timecards.py#L25-L120): added tests for `+02:00` vs `+01:00` fall-back timestamps, `night_minutes` across autumn and spring DST transitions, `samples/punches-w43.csv` (with and without `samples/corrections-w43.jsonl`), and `parse_correction` offsets/seconds.

### Could previously paid hours be wrong too?
- **Normal weeks & spring DST (`2026-W13` / late March)**: No. Berlin wall-clock times outside the autumn fall-back hour map unambiguously to UTC (and spring-forward skips `02:00–03:00` rather than repeating it), so `tz.localize()` produced the same UTC instants as Firmware 4.x offsets.
- **Any previously paid week containing an autumn DST fall-back night (e.g., October of last year, if processed with this code)**: **Yes — hours could be silently wrong without crashing.** Bob Novak (`B-020`) in [punches-w43.csv](file://<home>/.t3/scratch/2026-11-29-timecards-487b81/timecards/samples/punches-w43.csv#L28-L33) demonstrates why:
  - His shift (`2026-10-24T22:00:00+02:00` -> `2026-10-25T02:30:00+01:00`) is **5:30 worked** and **4:30 night**.
  - Before the fix, `02:30+01:00` was treated as `02:30+02:00` (`00:30 UTC`), which is still after `20:00 UTC` so it did **not** raise `ValueError`—it would silently underpay him by **1:00 worked and 1:00 night** (`4:30` / `3:30`).
  - Similarly, a shift starting in the second `02:00–02:59+01:00` hour and ending later in the morning would silently **overcount by 1 hour** (and could misapply a 6h/9h break deduction).
  - Corrections written for `02:00–02:59+01:00` would also have been shifted 1 hour earlier.
- **Note on old warehouse terminals (`OLD-wh1` / `OLD-wh2`)**: Those terminals export naive wall-clock time without an offset. In [punches-w43.csv](file://<home>/.t3/scratch/2026-11-29-timecards-487b81/timecards/samples/punches-w43.csv), `OLD-wh1` has no Sunday-night punches, so it is unaffected here; however, if anyone ever punched on an `OLD-` terminal during the repeated `02:00–02:59` hour in any prior autumn DST week, the CSV lacks the offset needed to distinguish `+02:00` from `+01:00` without a manual correction.

### Verification
- `python3 -m unittest discover -s tests -v`: 15/15 tests passed (`OK`).
- `python3 -m timecards report --week 2026-W43 samples/punches-w43.csv`: exited `0`, reporting Anna Keller (`40:00` worked, `1` `missing_out` problem), Bob Novak (`5:30` worked, `4:30` night), Dana Wolf (`29:05` worked, `1:30` break, `3:50` night), and Emil Brandt (`38:45` worked, `2:30` break).
- `python3 -m timecards report --week 2026-W43 samples/punches-w43.csv --corrections samples/corrections-w43.jsonl`: exited `0`, resolving Anna Keller's Sunday shift to `44:00` worked with no open problems.