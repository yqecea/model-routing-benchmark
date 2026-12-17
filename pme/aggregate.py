"""Unblind and roll up per task and per pstack role.

A run's combined score is the mean of its objective score and its judge score/5
(whichever exist). usage: pme aggregate OUT_DIR
"""

import json
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

from .common import RESULTS, load_task, save_json


def jscore(v: dict):
    xs = [x for k, x in v.items() if isinstance(x, (int, float)) and not isinstance(x, bool)]
    return st.mean(xs) / 5 if xs else None


def compute_summary(out: Path) -> dict:
    out = Path(out)
    runs = {r["id"]: r for r in json.loads((out / "runs.json").read_text())}
    res = json.loads((out / "results.json").read_text())
    meta = json.loads((out / "runmeta.json").read_text())
    key = json.loads((out / "label_key.json").read_text())
    judge = json.loads((out / "judge.json").read_text())["scores"] if (out / "judge.json").exists() else {}
    jid = {key[l]: v for l, v in judge.items() if l in key}
    cands = json.loads((Path(__file__).resolve().parents[1] / "candidates.json").read_text())

    rows = defaultdict(list)
    for rid, r in runs.items():
        if r.get("void") or rid not in meta:
            continue
        o = (res.get(rid) or {}).get("score")
        j = jscore(jid[rid]) if rid in jid else None
        parts = [x for x in (o, j) if x is not None]
        rows[(r["task"], r["model"])].append((st.mean(parts) if parts else None, o, j, meta[rid]["minutes"]))

    models = sorted({m for _, m in rows})
    per_task = {}
    for task in sorted({t for t, _ in rows}):
        per_task[task] = {}
        for m in models:
            xs = rows.get((task, m), [])
            if not xs:
                continue
            comb = [x[0] for x in xs if x[0] is not None]
            mean = lambda i: st.mean([x[i] for x in xs if x[i] is not None]) if any(x[i] is not None for x in xs) else None
            spread = (max(comb) - min(comb)) if len(comb) > 1 else None
            per_task[task][m] = {
                "combined": mean(0), "objective": mean(1), "judge": mean(2),
                "spread": spread, "minutes": mean(3), "n": len(xs),
            }

    roles = defaultdict(list)
    for task in per_task:
        for role in load_task(task)["roles"]:
            roles[role].append(task)
    per_role = {}
    for role, ts in sorted(roles.items()):
        per_role[role] = {}
        for m in models:
            c = [per_task[t][m]["combined"] for t in ts if per_task[t].get(m, {}).get("combined") is not None]
            mins = [per_task[t][m]["minutes"] for t in ts if per_task[t].get(m, {}).get("minutes") is not None]
            per_role[role][m] = {
                "combined": st.mean(c) if c else None,
                "minutes": st.mean(mins) if mins else None,
            }
    summary = {
        "per_task": per_task,
        "per_role": per_role,
        "models": {m: cands[m]["name"] for m in models if m in cands},
    }
    save_json(out / "summary.json", summary)
    return summary


def aggregate_plain(out: Path) -> dict:
    summary = compute_summary(out)
    pt = summary["per_task"]
    models = sorted(summary["models"])
    fmt = lambda x: "  -  " if x is None else f"{x:.2f}"
    print("task".ljust(22) + "".join(f"{m}: comb  obj   judge spread  min   ".ljust(40) for m in models))
    for task in sorted(pt):
        line = task.ljust(22)
        for m in models:
            v = pt[task].get(m, {})
            line += f"   {fmt(v.get('combined'))}  {fmt(v.get('objective'))}  {fmt(v.get('judge'))}  {fmt(v.get('spread'))}  {fmt(v.get('minutes'))}".ljust(40)
        print(line)
    print("\nrole".ljust(34) + "".join(f"{m} comb  min   ".ljust(18) for m in models) + "tasks")
    for role, v in summary["per_role"].items():
        line = role.ljust(34)
        for m in models:
            line += f"{fmt(v[m]['combined'])}  {fmt(v[m]['minutes'])}".ljust(18)
        print(line)
    return summary


def _pct(x):
    return "n/a" if x is None else f"{x:.2f}"


def _winner(models, row):
    if len(models) != 2:
        return "n/a"
    a, b = models
    if row.get(a, {}).get("combined") is None or row.get(b, {}).get("combined") is None:
        return "n/a"
    gap = row[a]["combined"] - row[b]["combined"]
    spread = max(row[a].get("spread") or 0, row[b].get("spread") or 0)
    if abs(gap) <= spread:
        return "tie"
    return a if gap > 0 else b


def _token_model(rid: str):
    m = re.search(r"-([A-Z])\d+$", rid)
    return m.group(1) if m else "?"


def report_markdown(results_dir: Path = RESULTS) -> str:
    batches = [d for d in sorted(Path(results_dir).iterdir()) if (d / "summary.json").exists()]
    lines = []
    all_tasks = []
    for d in batches:
        s = json.loads((d / "summary.json").read_text())
        pt, pr, model_names = s["per_task"], s["per_role"], s["models"]
        models = sorted(model_names)
        lines.append(f"## Batch `{d.name}`")
        lines.append("")
        if (d / "NOTES.md").exists():
            first = (d / "NOTES.md").read_text().strip().splitlines()
            if first:
                lines.append(f"> {first[0]}")
                lines.append("")
        lines.append("Models: " + ", ".join(f"**{k}** = {v}" for k, v in model_names.items()))
        lines.append("")
        lines.append("| Model | Tasks | Mean combined | Mean minutes/task |")
        lines.append("|---|---:|---:|---:|")
        for m in models:
            vals = [v[m]["combined"] for v in pt.values() if v.get(m, {}).get("combined") is not None]
            mins = [v[m]["minutes"] for v in pt.values() if v.get(m, {}).get("minutes") is not None]
            lines.append(f"| {m}: {model_names[m]} | {len(vals)} | {_pct(st.mean(vals) if vals else None)} | {_pct(st.mean(mins) if mins else None)} |")
        if len(models) == 2:
            wins = defaultdict(int)
            for v in pt.values():
                wins[_winner(models, v)] += 1
            lines.append("")
            lines.append("Wins use the pre-registered rule: a gap smaller than the largest within-task trial spread is a tie. "
                         f"Counts: {models[0]} {wins.get(models[0], 0)}, {models[1]} {wins.get(models[1], 0)}, tie {wins.get('tie', 0)}.")
        lines.append("")
        lines.append("### Per role")
        lines.append("")
        header = "| Role | Tasks |" + "".join(f" {m} combined | {m} min |" for m in models)
        sep = "|---|---:|" + "---:|---:|" * len(models)
        lines.append(header)
        lines.append(sep)
        role_tasks = defaultdict(list)
        for t in pt:
            for role in load_task(t)["roles"]:
                role_tasks[role].append(t)
        for role in sorted(pr):
            cells = "".join(f" {_pct(pr[role].get(m, {}).get('combined'))} | {_pct(pr[role].get(m, {}).get('minutes'))} |" for m in models)
            lines.append(f"| {role} | {len(role_tasks[role])} |{cells}")
        lines.append("")
        lines.append("### Per task")
        lines.append("")
        header = "| Task | Roles |" + "".join(f" {m} obj | {m} judge | {m} comb | {m} min |" for m in models) + " Max spread | Winner |"
        sep = "|---|---:|" + "---:|---:|---:|---:|" * len(models) + "---:|---|"
        lines.append(header)
        lines.append(sep)
        for t in sorted(pt):
            v = pt[t]
            roles = ", ".join(load_task(t)["roles"])
            cells = ""
            for m in models:
                x = v.get(m, {})
                cells += f" {_pct(x.get('objective'))} | {_pct(x.get('judge'))} | {_pct(x.get('combined'))} | {_pct(x.get('minutes'))} |"
            spread = max((v.get(m, {}).get("spread") or 0) for m in models)
            lines.append(f"| {t} | {roles} |{cells} {spread:.3f} | {_winner(models, v)} |")
        lines.append("")
        if (d / "tokens.json").exists():
            toks = json.loads((d / "tokens.json").read_text())
            by_model = defaultdict(list)
            statuses = defaultdict(set)
            for rid, v in toks.items():
                if not isinstance(v, dict):
                    continue
                m = v.get("model") or _token_model(rid)
                if v.get("inputTokens") is not None:
                    by_model[m].append(v)
                else:
                    statuses[m].add(str(v.get("usageStatus") or v.get("status")))
            lines.append("### Reported token usage")
            lines.append("")
            lines.append("| Model | Runs with usage | Mean input | Mean cached input | Mean output | Mean reasoning |")
            lines.append("|---|---:|---:|---:|---:|---:|")
            for m in models:
                vals = by_model.get(m, [])
                if vals:
                    mean_in = round(st.mean(v['inputTokens'] for v in vals))
                    mean_cached = round(st.mean(v.get('cachedInputTokens') or 0 for v in vals))
                    mean_out = round(st.mean(v['outputTokens'] for v in vals))
                    mean_reas = round(st.mean(v.get('reasoningTokens') or 0 for v in vals))
                    lines.append(f"| {m} | {len(vals)} | {mean_in:,} | {mean_cached:,} | {mean_out:,} | {mean_reas:,} |")
                else:
                    st_txt = ", ".join(sorted(x for x in statuses.get(m, set()) if x)) or "unavailable"
                    lines.append(f"| {m} | 0 | {st_txt} | - | - | - |")
            lines.append("")
            lines.append("No per-token price was collected for either model; minutes are the measured cost proxy.")
            lines.append("")
        for t in pt:
            all_tasks.append((d.name, t, pt[t]))

    lines.append("## Cross-batch role rollup (descriptive, conditions differ)")
    lines.append("")
    all_models = sorted({m for _, _, v in all_tasks for m in v})
    header = "| Role | Batch-task pairs |" + "".join(f" {m} combined | {m} min |" for m in all_models)
    sep = "|---|---:|" + "---:|---:|" * len(all_models)
    lines.append(header)
    lines.append(sep)
    role_vals = defaultdict(lambda: {m: {"c": [], "m": []} for m in all_models})
    for _, t, v in all_tasks:
        for role in load_task(t)["roles"]:
            for m in all_models:
                if v.get(m, {}).get("combined") is not None:
                    role_vals[role][m]["c"].append(v[m]["combined"])
                    role_vals[role][m]["m"].append(v[m]["minutes"])
    for role in sorted(role_vals):
        n = max((len(role_vals[role][m]["c"]) for m in all_models), default=0)
        cells = "".join(
            f" {_pct(st.mean(role_vals[role][m]['c']) if role_vals[role][m]['c'] else None)} | "
            f"{_pct(st.mean(role_vals[role][m]['m']) if role_vals[role][m]['m'] else None)} |"
            for m in all_models
        )
        lines.append(f"| {role} | {n} |{cells}")
    lines.append("")
    return "\n".join(lines) + "\n"
