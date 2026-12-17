# batch-planner

Every night about two hundred batch jobs (ETL, reindexing, model refreshes) run on our worker pool. The planner
decides which machine runs each job; jobs on one machine run back to back. The night is over when the last
machine finishes, so the planner's job is to make that as early as possible.

Rules a plan must follow (`planner/model.py`, `problems()`):

- a job that needs a tag (`gpu`, `highmem`, `ssd`) runs only on a machine with that tag;
- replicas of one service (same `group`) never share a machine;
- every job is planned exactly once.

Operational limits for `planner.heuristic.schedule(instance)`:

- deterministic: the same night always gives the same plan (ops diff plans between runs);
- at most 2 seconds per night on the ops box, single process, standard library only.

`tools/measure.py` plans the 8 reference nights and prints the metric: mean makespan divided by the lower bound
from `model.lower_bound()`. Lower is better; 1.0 would be perfect.

Tests: `python -m unittest discover -s tests`
