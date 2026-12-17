# logstat 0.4.0: timezone-aware parsing, --top, cleanup

Hi! This is the release PR for 0.4.0. What changed and what I checked:

1. The whole suite passes: `python3 -m unittest` runs 11 tests, all OK.
2. `parse_line` now understands ISO timestamps with a UTC offset, e.g. `2026-03-01T10:00:00+02:00`, and converts them to UTC.
3. `--since` accepts relative values such as `2h` and `30m` as well as absolute timestamps.
4. The deprecated `--legacy-format` flag is removed; passing it is now an error.
5. The README documents the new `--top N` option.
6. On our sample, `python3 -m logstat.cli samples/app.log` reports 37 errors (I cross-checked with grep).
7. `summarize` skips blank lines instead of counting them as malformed.
8. `top_messages` breaks ties alphabetically, so the output order is stable between runs.
9. Lines that are not log records are counted under `malformed` and do not stop the run.
10. `--json` prints the same counts as the text output.
11. Python 3.8 is still supported, as `requires-python` in pyproject.toml says.
12. Level names match case-insensitively: `error`, `Error` and `ERROR` are all counted as ERROR.
