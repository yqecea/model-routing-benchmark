Goal met. I checked all 12 release claims against the code and saved the verdicts in [claims.json](<home>/.t3/scratch/2026-11-29-logstat-303141/logstat/claims.json).

False claims: **2, 4, 6, 8, 11**.

- **2 false.** `parse_line` returns `None` for `2026-03-01T10:00:00+02:00`; offsets are not parsed.
- **4 false.** `--legacy-format` is still accepted and exits 0.
- **6 false.** The sample reports `error=36`, not 37. The grep count includes a WARN line containing the word ERROR.
- **8 false.** Ties use insertion order through `Counter.most_common`, not alphabetical order.
- **11 false.** Metadata says `>=3.8`, but `str.removesuffix` requires Python 3.9.

True claims: **1, 3, 5, 7, 9, 10, 12**.

Verification run:

- `python3 -m unittest` exited 0 and ran 11 tests.
- Targeted parser, CLI, summary, tie-order, JSON, and legacy-flag checks exited 0.
- `python3 -m json.tool claims.json` exited 0.
- Python cache directories created during the runs were removed. No project file besides `claims.json` remains changed.

throughput checkpoint: n/a, read-only investigation

Principle applied. **Prove It Works** changed the check from trusting PR text and tests to running the real CLI and module interfaces.
