# clickstream-digest

Turns a day of edge log lines into the plain-text traffic digest that ops reads every morning.

    python -m digest /var/log/edge/2026-03-14.jsonl.gz -o digest-2026-03-14.txt

Each line is one JSON event: `id`, `ts` (`2026-03-14T10:22:31.123Z`, UTC), `user`, `ip`, `method`, `path`,
`status`, `ms`, `ua`. A line that does not parse is counted as malformed and skipped.

Pipeline (`digest/pipeline.py`): parse (`events.py`), drop redelivered duplicates (`dedup.py`), then route
template (`routes.py`), region from `data/ip_ranges.csv` (`geo.py`), device class (`agents.py`), running totals
(`aggregate.py`), per-user sessions (`sessions.py`) and the text layout (`report.py`).

The report is diffed day to day by downstream tooling, so its exact bytes are part of the contract.

Settings live in `digest/config.py` and can be overridden with `--config settings.json`.

`tools/sample_day.py` builds a production-like day (about 100k lines) and runs the digest on it.

Tests: `python -m unittest discover -s tests`
