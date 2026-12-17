# timecards

Turns the CSV export of our punch terminals into weekly hours for payroll (two sites, both in Berlin).

```
python3 -m timecards report --week 2026-W43 export.csv [--corrections fixes.jsonl] [--csv payroll.csv]
```

- Export columns: `seq,badge,name,event,timestamp,terminal`. Firmware 4.x terminals write
  `2026-10-25T02:40:00+02:00`; the two old warehouse terminals write site wall-clock time without an
  offset (`2026-10-25 02:40`).
- Punches are paired per badge in terminal order (`seq`): in, then out.
- A session counts on the site-local day it started. Breaks follow ArbZG section 4 (30 minutes after 6 hours,
  45 after 9). Night premium counts the minutes between 23:00 and 06:00 site time.
- Missing clock-outs and clock-outs without a clock-in are listed as problems under the worker.
- A session that ends before it starts is a data error: the report refuses to run, because payroll must
  never silently drop or invent hours. Fix the export or add a correction.
- Corrections (JSON lines, see `timecards/corrections.py`) replace a punch by seq or add a new one.

Internally every time is an aware UTC datetime; site time is only used for days, weeks and the night window.

Tests: `python3 -m unittest discover -s tests`
