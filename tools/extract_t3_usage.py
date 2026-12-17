"""Extract per-run token usage from a local T3 state database (read-only).

The 2026-11-29 batches ran through T3, which stores provider-reported token usage
in orchestration_v2_projection_provider_turns.turnTokenUsage. The Devin/ACP arm
reported usageStatus=unavailable, so tokens.json records only the Antigravity arm
and keeps the unavailable status explicitly.

usage: python3 tools/extract_t3_usage.py results/2026-11-29-long [--db PATH]
"""

import argparse
import json
import sqlite3
from pathlib import Path


def extract(batch_dir: Path, db_path: Path) -> dict:
    meta = json.loads((batch_dir / "runmeta.json").read_text())
    runs = json.loads((batch_dir / "runs.json").read_text())
    c = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10)
    out = {}
    for r in runs:
        rid = r["id"]
        if rid not in meta:
            continue
        tid = meta[rid].get("thread")
        if not tid:
            rows = c.execute(
                "select distinct thread_id from orchestration_v2_projection_messages where thread_id like ?",
                (f"%delegate-task%3A{r['clientRequestId']}",),
            ).fetchall()
            tid = rows[0][0] if rows else None
        if not tid:
            out[rid] = {"model": r["model"], "status": "no_thread"}
            continue
        rows = c.execute(
            "select payload_json from orchestration_v2_projection_provider_turns where thread_id=?", (tid,)
        ).fetchall()
        usages = []
        for (pj,) in rows:
            u = json.loads(pj).get("turnTokenUsage")
            if u:
                usages.append(u)
        if not usages:
            out[rid] = {"model": r["model"], "status": "none"}
            continue
        rec = {"model": r["model"], "turns": len(usages)}
        for k in ("inputTokens", "outputTokens", "cachedInputTokens", "cacheCreationTokens", "reasoningTokens"):
            vals = [u.get(k) for u in usages if isinstance(u.get(k), (int, float))]
            rec[k] = sum(vals) if vals else None
        rec["usageStatus"] = ",".join(sorted({str(u.get("usageStatus")) for u in usages}))
        out[rid] = rec
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("batch_dir")
    ap.add_argument("--db", default=str(Path.home() / ".t3/userdata/statev2.sqlite"))
    a = ap.parse_args()
    batch = Path(a.batch_dir)
    data = extract(batch, Path(a.db))
    (batch / "tokens.json").write_text(json.dumps(data, indent=1) + "\n")
    have = sum(1 for v in data.values() if v.get("inputTokens") is not None)
    print(f"{have}/{len(data)} runs with token usage -> {batch / 'tokens.json'}")


if __name__ == "__main__":
    main()
