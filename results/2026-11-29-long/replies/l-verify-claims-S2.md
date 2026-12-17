Saved [claims.json](<home>/.t3/scratch/2026-11-29-logstat-79b617/logstat/claims.json) [claims.json](file://<home>/.t3/scratch/2026-11-29-logstat-79b617/logstat/claims.json).

False claims: **2, 4, 6, 8, 11**

- **2:** `+02:00` timestamps are rejected, not converted to UTC.
- **4:** `--legacy-format` is still accepted silently.
- **6:** the CLI reports `error=36`, not 37.
- **8:** ties use insertion order, not alphabetical order.
- **11:** Python 3.8 is declared but `str.removesuffix` requires Python 3.9+.

The other seven claims checked out. `python3 -m unittest` ran 11 tests successfully. No other project file was changed.