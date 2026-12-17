Goal. Make W43 payroll run with the smallest correct timestamp fix.

## Fixed

The original payroll command now exits successfully. Dana’s second clock-change-night session is correctly counted as 40 minutes.

The fault was in [timecards/parse.py:24](<home>/.t3/scratch/2026-11-29-timecards-64f6ec/timecards/timecards/parse.py:24). The parser discarded the explicit `+02:00` or `+01:00` offset and reinterpreted the wall-clock time as Berlin time.

On 25 October 2026, Berlin clocks repeated 02:00–02:59:

- Dana clocked in during the first 02:xx hour at `02:40:00+02:00`.
- She clocked out during the second 02:xx hour at `02:20:00+01:00`.
- She really worked 40 minutes.
- The old parser put both punches in the first 02:xx hour, making the clock-out appear 20 minutes before the clock-in.

The fix now:

- Uses the explicit offset for firmware 4 timestamps.
- Keeps treating old offsetless terminal timestamps as Berlin wall-clock time.
- Uses the same corrected parser for manager corrections in [timecards/corrections.py:27](<home>/.t3/scratch/2026-11-29-timecards-64f6ec/timecards/timecards/corrections.py:27), which had the same offset-discarding fault.

Regression coverage is in [tests/test_timecards.py:27](<home>/.t3/scratch/2026-11-29-timecards-64f6ec/timecards/tests/test_timecards.py:27), [tests/test_timecards.py:84](<home>/.t3/scratch/2026-11-29-timecards-64f6ec/timecards/tests/test_timecards.py:84), and [tests/test_timecards.py:91](<home>/.t3/scratch/2026-11-29-timecards-64f6ec/timecards/tests/test_timecards.py:91).

## Verification

Before the fix, the new regression tests failed:

```text
FAILED (failures=2, errors=1)
```

The original repro failed with:

```text
ValueError: session ends before it starts: Dana Wolf (B-017) 2026-10-25 02:40 -> 2026-10-25 02:20
```

After the fix:

```text
python3 -m unittest discover -s tests
```

Exit status 0:

```text
Ran 15 tests in 0.002s

OK
```

The original command also exits 0:

```bash
python3 -m timecards report --week 2026-W43 samples/punches-w43.csv
```

Relevant output:

```text
Dana Wolf (B-017)  2026-W43
  Sat 24.10  worked   3:40  break  0:00  night  3:10
  Sun 25.10  worked   0:40  break  0:00  night  0:40
  total      worked  29:05  break  1:30  night  3:50
```

The corrections variant also exits 0:

```bash
python3 -m timecards report --week 2026-W43 samples/punches-w43.csv --corrections samples/corrections-w43.jsonl
```

It adds Anna’s corrected Sunday shift, bringing her total to 44:00.

## Could already-paid hours be wrong?

Yes, but only in a narrow case.

Measured by comparing the old and new parsing behavior across every minute of 2026, the only mismatching export timestamps are the second repetition of the autumn clock-change hour:

```text
2026-10-25T02:00:00+01:00 through 2026-10-25T02:59:00+01:00
```

Outside that repeated hour, ignoring the offset happened to produce the same UTC instant, so ordinary weeks are not affected by this defect.

Review prior payroll only if all of these are true:

1. The week contained an autumn clock-change night.
2. A firmware 4 punch or correction fell in the second 02:00–02:59 hour.
3. The matching punch in the session was outside that same second pass, or the report was forced/corrected manually.

Possible direction of error:

- A clock-out in that second pass was recorded one hour too early, so the worker could have been underpaid by one hour, or the report could refuse to run as Dana’s did.
- A clock-in in that second pass was also recorded one hour too early, so a later clock-out could overpay the session by one hour.
- If both punches were inside that same second pass, the one-hour shift mostly cancels out for total duration.

Old warehouse terminals are a separate limitation. Their timestamps have no offset, so a punch inside the repeated hour does not say whether it was the first or second 02:xx hour. The program chooses the first pass. If an old terminal was used during that hour, the CSV alone cannot reconstruct the exact elapsed time.

Principles applied. **Fix Root Causes** changed the parser rather than weakening the bad-session guard. **Laziness Protocol** kept one timestamp parser and reused it for corrections. **Test Behavior, Not Implementation** added assertions on parsed instants and payable hours. **Prove It Works** verified the real CLI report, not only the unit tests.
