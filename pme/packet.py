"""Build the blind judge packet: replies + files + objective checks under random labels.

No model names and no timing (speed would unblind). usage: pme packet OUT
"""

import json
import random
import re
import shutil
from pathlib import Path

from .common import TASKS, load_task, save_json

LEAK = re.compile(r"(?i)(swe-?2|devin|acpRegistry|antigravity|gemini|hydrogen|provider/model|dispatch ledger)")


def build_packet(out: Path) -> dict:
    out = out.resolve()
    P = out / "packet"
    shutil.rmtree(P, ignore_errors=True)
    runs = json.loads((out / "runs.json").read_text())
    res = json.loads((out / "results.json").read_text()) if (out / "results.json").exists() else {}
    meta = json.loads((out / "runmeta.json").read_text())
    finished = [r for r in runs if r["id"] in meta and not r.get("void")]
    rnd = random.Random(sum(map(ord, out.name)))
    key = {}
    for task in sorted({r["task"] for r in finished}):
        t = load_task(task)
        items = [r for r in finished if r["task"] == task]
        rnd.shuffle(items)
        tdir = P / task
        tdir.mkdir(parents=True)
        shutil.copy(TASKS / task / "rubric.md", tdir / "RUBRIC.md")
        for i, r in enumerate(items):
            label = f"{task.upper()}-{chr(65 + i)}"
            assert label not in key, label
            key[label] = r["id"]
            d = Path(r["dir"])
            body = [f"# Submission {label}\n", "## Reply to the user\n"]
            reply_path = out / "replies" / f"{r['id']}.md"
            body.append(reply_path.read_text(encoding="utf-8") if reply_path.exists() else "")
            for pat in t.get("packet_files", []):
                for f in sorted(d.glob(pat)) if d.exists() else []:
                    if f.is_file() and "__pycache__" not in f.parts and f.stat().st_size < 60_000:
                        body.append(f"\n## File {f.relative_to(d)}\n```\n{f.read_text(errors='replace')}\n```\n")
            m = meta[r["id"]]
            checks = {
                "objective": res.get(r["id"]),
                "commands_run": m.get("commands"),
                "agent_sandbox_calls": m.get("sandbox_calls"),
                "sandbox_refusals_seen": m.get("rc75"),
                "git_calls": m.get("git_calls"),
            }
            body.append(f"\n## Objective checks (run by the organiser)\n```json\n{json.dumps(checks)}\n```\n")
            text = "\n".join(body).replace(str(d), "<project>")
            text = re.sub(r"/home/[^/\s)\]]+/\.t3/userdata/providers/[^\s)\]]+", "<scratch>", text)
            (tdir / f"{label}.md").write_text(
                "\n".join(l for l in text.splitlines() if not LEAK.search(l)), encoding="utf-8"
            )
    save_json(out / "label_key.json", key)
    for t in sorted(P.iterdir()):
        print(t.name, sorted(x.name for x in t.iterdir()))
    return key
