Payroll is unblocked. Dana really did work that night. Her clock-out only looked earlier because 25 October 2026 was the Berlin daylight-saving fallback night.

## What was wrong

On that night, local times from 02:00 to 02:59 happened twice:

- Dana clocked in at `02:40:00+02:00`, which was `00:40 UTC`.
- She clocked out at `02:20:00+01:00`, which was `01:20 UTC`.
- The session lasted 40 minutes.

The parser cut off the UTC offset and treated both wall-clock times as the first pass through the repeated hour. It therefore read the clock-out as `00:20 UTC`, one hour too early, producing a session of minus 20 minutes.

The same offset-dropping logic existed in correction parsing.

## What changed

- `parse_timestamp` now honors an explicit UTC offset when the terminal writes one. Naive old-terminal timestamps still use Berlin wall-clock rules. [parse.py:24-33](file://<home>/.t3/scratch/2026-11-29-timecards-8a4827/timecards/timecards/parse.py)
- Corrections now use the same timestamp parser instead of truncating the timestamp and ignoring its offset. [corrections.py:28-32](file://<home>/.t3/scratch/2026-11-29-timecards-8a4827/timecards/timecards/corrections.py)
- Added regression coverage for the repeated hour, Dana's 40-minute session, and corrections in the repeated hour. [test_timecards.py:27-29](file://<home>/.t3/scratch/2026-11-29-timecards-8a4827/timecards/tests/test_timecards.py) [test_timecards.py:83-86](file://<home>/.t3/scratch/2026-11-29-timecards-8a4827/timecards/tests/test_timecards.py) [test_timecards.py:97-99](file://<home>/.t3/scratch/2026-11-29-timecards-8a4827/timecards/tests/test_timecards.py)

## Verification

The original failing output was:

```text
ValueError: session ends before it starts: Dana Wolf (B-017) 2026-10-25 02:40 -> 2026-10-25 02:20
```

Before the production change, the new tests failed for the intended reason:

```text
AssertionError: datetime.datetime(2026, 10, 25, 0, 20, tzinfo=datetime.timezone.utc) != datetime.datetime(2026, 10, 25, 1, 20, tzinfo=datetime.timezone.utc)
ValueError: session ends before it starts: Ida (B-1) 2026-10-25 02:40 -> 2026-10-25 02:20
FAILED (failures=2, errors=1)
```

After the fix, `python3 -m timecards report --week 2026-W43 samples/punches-w43.csv` exited 0. Dana's verbatim report lines are:

```text
Dana Wolf (B-017)  2026-W43
  Wed 21.10  worked   8:15  break  0:30  night  0:00
  Thu 22.10  worked   8:15  break  0:30  night  0:00
  Fri 23.10  worked   8:15  break  0:30  night  0:00
  Sat 24.10  worked   3:40  break  0:00  night  3:10
  Sun 25.10  worked   0:40  break  0:00  night  0:40
  total      worked  29:05  break  1:30  night  3:50
```

Other checks:

- `python3 -m unittest discover -s tests` exit 0, `Ran 15 tests ... OK`.
- Payroll CSV generation with the supplied corrections file exited 0.
- Dana's payroll CSV row was `B-017,Dana Wolf,2026-W43,29.08,1.50,3.83,0`. The decimal values are rounded hours for 29 hours 05 minutes worked and 3 hours 50 minutes night work.

The `witness` receipt tool requires a git repository. This project is not one, and the machine instructions prohibit `git init` here, so the red-before-green evidence is the test output above rather than a witness receipt.

## Could already paid hours be wrong

Yes, but the affected cases are narrow.

For firmware 4 terminals, only timestamps in the second pass through the repeated autumn hour were misread. I scanned every minute of 2026 as a firmware 4 timestamp. Exactly 60 minute instants were misread, from `2026-10-25T02:00:00+01:00` through `2026-10-25T02:59:00+01:00`. The count is bounded by the length of the repeated hour. Weeks outside that repeated hour are unaffected by this parser bug because the ignored offset and the Berlin wall-clock interpretation resolve to the same UTC instant.

In this export, exactly two punches were misread:

```text
4131 B-017 Dana Wolf out 2026-10-25T02:20:00+01:00
4132 B-020 Bob Novak out 2026-10-25T02:30:00+01:00
```

Bob shows why old payroll could be wrong even when the report did not crash. His session was 270 minutes under the old parser and 330 minutes with the written offsets. That is a one-hour undercount. The reverse is also possible. A clock-in during the second pass with a later clock-out could have produced an overcount.

There is a separate limitation for the old warehouse terminals. Their timestamps have no offset, so the export itself cannot distinguish the first and second pass through 02:00 to 02:59. The program still chooses the first pass for those naive timestamps. If old-terminal workers clocked during that hour in earlier payrolls, those rows need independent evidence or manual corrections. This sample has no old-terminal punches in that repeated hour.

For payroll, use the corrections file as well:

```bash
python3 -m timecards report --week 2026-W43 samples/punches-w43.csv --corrections samples/corrections-w43.jsonl --csv payroll-w43.csv
```

Principles applied. Fix Root Causes changed timestamp parsing instead of guarding the report error. Boundary Discipline kept offset handling at the CSV and correction input boundary. Test Behavior locked observable parse and report results. Laziness Protocol reused one parser instead of adding a second correction-specific fix. Prove It Works used the real CLI and generated payroll CSV.
