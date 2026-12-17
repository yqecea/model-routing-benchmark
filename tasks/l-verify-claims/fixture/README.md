# logstat

Summarizes an application log: how many records per level, how many lines were not records,
and the most frequent error messages.

    python3 -m logstat.cli samples/app.log
    python3 -m logstat.cli samples/app.log --since 2h --json

Options:

- `--since VALUE` only counts records newer than VALUE: `2h`, `30m`, `1d`, or a timestamp.
- `--top N` shows the N most frequent ERROR messages (default 5).
- `--json` prints the same counts as JSON.

Run the tests with `python3 -m unittest`.
