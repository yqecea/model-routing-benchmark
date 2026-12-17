import json
import shutil
import tempfile
import unittest
from pathlib import Path

from pme.aggregate import compute_summary, report_markdown
from pme.common import RESULTS, TASKS
from pme.grade import grade_runs
from pme.packet import build_packet
from pme.runner import record_run, run_batch
from pme.selfcheck import run_selfcheck
from pme.setup import init_runs


class FrozenDataTests(unittest.TestCase):
    def test_frozen_summaries_reproduce_from_raw(self):
        for batch in ("2026-11-29-short", "2026-11-29-long"):
            src = RESULTS / batch
            expected = json.loads((src / "summary.json").read_text())
            with tempfile.TemporaryDirectory() as tmp:
                d = Path(tmp) / batch
                shutil.copytree(src, d)
                got = compute_summary(d)
                self.assertEqual(set(got["per_task"]), set(expected["per_task"]))
                for task, models in expected["per_task"].items():
                    for m, vals in models.items():
                        for key in ("combined", "objective", "judge", "spread", "minutes"):
                            a, b = got["per_task"][task][m][key], vals[key]
                            if a is None or b is None:
                                self.assertEqual(a, b)
                            else:
                                self.assertAlmostEqual(a, b, places=9)
                for role, models in expected["per_role"].items():
                    for m, vals in models.items():
                        for key in ("combined", "minutes"):
                            a, b = got["per_role"][role][m][key], vals[key]
                            if a is None or b is None:
                                self.assertEqual(a, b)
                            else:
                                self.assertAlmostEqual(a, b, places=9)

    def test_report_contains_both_batches_and_roles(self):
        text = report_markdown(RESULTS)
        self.assertIn("2026-11-29-long", text)
        self.assertIn("2026-11-29-short", text)
        self.assertIn("swarm workers", text)
        self.assertIn("H combined", text)


class GraderTests(unittest.TestCase):
    def test_selfcheck_representative_tasks(self):
        ok, rows = run_selfcheck(["s-ledger", "l-bugfix-py"])
        self.assertTrue(ok)
        self.assertEqual({r["task"] for r in rows}, {"s-ledger", "l-bugfix-py"})


class EndToEndCliTests(unittest.TestCase):
    def test_init_run_packet_grade_aggregate(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "batch"
            runs = init_runs(out, ["H"], ["s-ledger"], trials=1, workdir=out / "work")
            self.assertEqual(len(runs), 1)
            rid = runs[0]["id"]
            self.assertTrue(Path(runs[0]["dir"]).is_dir())
            # idempotent init
            runs_again = init_runs(out, ["H"], ["s-ledger"], trials=1, workdir=out / "work")
            self.assertEqual(len(runs_again), 1)

            # run with a trivial external command, then overwrite reply/project with reference
            run_batch(out, 'printf "%s" "$PME_RUN_ID"', timeout=30)
            self.assertEqual((out / "replies" / f"{rid}.md").read_text(), rid)
            shutil.copytree(TASKS / "s-ledger" / "reference", runs[0]["dir"], dirs_exist_ok=True)
            record_run(out, rid, out / "replies" / f"{rid}.md", minutes=1.2, commands=3)

            res = grade_runs(out)
            self.assertEqual(res[rid]["score"], 1.0)
            key = build_packet(out)
            self.assertEqual(set(key.values()), {rid})
            packet_text = next((out / "packet").rglob("*.md")).read_text().lower()
            self.assertNotIn("gemini", packet_text)
            self.assertNotIn("devin", packet_text)

            summary = compute_summary(out)
            self.assertAlmostEqual(summary["per_task"]["s-ledger"]["H"]["combined"], 1.0)
            self.assertEqual(summary["per_task"]["s-ledger"]["H"]["n"], 1)
            report = report_markdown(Path(tmp))
            self.assertIn("s-ledger", report)
            self.assertIn("batch", report)

    def test_unknown_model_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                init_runs(Path(tmp) / "batch", ["Z"], ["s-ledger"], trials=1)


if __name__ == "__main__":
    unittest.main()
