import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planner.heuristic import schedule  # noqa: E402
from planner.instances import generate  # noqa: E402
from planner.model import Instance, lower_bound, makespan, problems  # noqa: E402


class PlannerTest(unittest.TestCase):
    def test_plans_are_valid(self):
        for seed in (2, 5):
            inst = generate(seed)
            self.assertEqual(problems(inst, schedule(inst)), [])

    def test_same_night_same_plan(self):
        inst = generate(3)
        self.assertEqual(schedule(inst), schedule(Instance.from_dict(inst.to_dict())))

    def test_within_time_limit(self):
        inst = generate(7)
        t = time.perf_counter()
        schedule(inst)
        self.assertLess(time.perf_counter() - t, 2.0)

    def test_never_beats_lower_bound(self):
        inst = generate(1)
        self.assertGreaterEqual(makespan(inst, schedule(inst)), lower_bound(inst) - 1e-9)


if __name__ == "__main__":
    unittest.main()
