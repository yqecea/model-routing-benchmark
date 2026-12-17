# Model Routing Benchmark for Coding Agents

[![CI](https://github.com/yqecea/model-routing-benchmark/actions/workflows/ci.yml/badge.svg)](https://github.com/yqecea/model-routing-benchmark/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Which model should fill each role of a coding-agent stack — bug-fix, feature work, review, swarm workers, judgment — and what does that choice cost in time? This repository measures it on ordinary-looking tasks with a hidden oracle and a blind judge, then rolls the results up by role.

The measurement below is a real run batch from **29 November 2026** (`results/2026-11-29-short`, `results/2026-11-29-long`). It compares two models on 17 task suites. Nothing in this README is simulated: every score, spread, minute and token count comes from the files in `results/` and can be regenerated with `python3 -m pme report` or re-derived from raw `results.json` / `judge.json` with `python3 -m pme aggregate`.

## Headline findings (measured 29 Nov 2026)

Models under test:

- **H** — Gemini 4 Hydrogen high (`antigravity`, model `gemini-4-hydrogen`, `thought_level=high`)
- **S** — SWE-2.1 high (`acpRegistry_devin`, model `swe-2-1-medium`, `thought_level=high`)

| Batch | Model | Tasks | Mean combined | Mean minutes/task | Wins (gap > spread) | Ties |
|---|---|---:|---:|---:|---:|---:|
| Long (controlled) | H | 9 | 0.91 | 2.86 | 2 | 4 |
| Long (controlled) | S | 9 | 0.89 | 14.33 | 3 | 4 |
| Short (imported first run) | H | 6 | 0.96 | 1.44 | 1 | 5 |
| Short (imported first run) | S | 6 | 0.92 | 5.90 | 0 | 5 |

- **Quality is mostly tied within trial spread; speed is not.** On the controlled long batch S took **5.0× longer per task** than H (14.33 min vs 2.86 min) while the mean combined score differed by 0.026 (0.913 vs 0.887). Under the stated tie rule, 4 of 9 long tasks were ties, S won 3 (`l-feature-ts`, `l-judge-rank`, `l-refactor-py`) and H won 2 (`l-codemod-ts`, `l-verify-claims`).
- **Role routing is not one global ranking.** H is the fast default for swarm workers, bug-fix and prose (`swarm workers`: H 0.99 vs S 0.94, 1.42 vs 5.72 min on long). S is stronger on some long feature/refactoring and judgment tasks (`feature, refactoring`: S 0.94 vs H 0.83 on long). When S's 12–25 min latency is acceptable, route long multi-file work to S; keep short/fast work on H.
- **Interrogate/review work is high-variance and must not be routed on one task.** On `l-interrogate-bash` H scored 0.97 vs S 0.56, but S's two valid trials differed by 0.80 (one run wrote into the wrong directory and scored 0), so the gap is a tie under the spread rule. On the short `s-uploads` review task both scored 0.95.
- **Token usage was only reported by one provider.** H reported usage on all 12 short runs (mean 493k input / 12k output tokens) and all 18 long runs (mean 746k input / 28k output tokens, 654k of input cached). S reported `usageStatus=unavailable` on every run. No per-token price was collected for either model, so **minutes are the measured cost proxy** and token counts are reported separately, not converted into invented dollars.
- **Two tasks were not measured.** `l-perf-py` and `l-hillclimb-py` grade timing inside `agent-sandbox`, which needs 4,640–4,896 MiB free memory; the shared 16 GB machine stayed near 3.4 GB free. Their briefs are in `runs.json`; they are excluded from every score rather than guessed.

## Method

### Task suites

There are **17 task suites** in `tasks/`: 11 long-horizon (`l-*`) and 6 short (`s-*`). Each suite is a small synthetic project and contains:

- `task.json` — project name, pstack roles it informs, domain, horizon, read-only flag, visible packet files, and the user-style prompt shown to the model;
- `fixture/` — the files the model receives in a fresh scratch directory;
- `hidden/` — the oracle data the model never sees during the run;
- `grade.py` — the hidden-oracle grader (objective score 0–1, printed as one JSON line);
- `reference/` and `naive/` overlays — used only to calibrate the grader;
- `rubric.md` — task-specific judge instructions, never shown to the model.

The tasks deliberately look like ordinary owner requests. Nothing a model sees names the experiment, the benchmark or the other candidate. The collector records `read_harness` when a transcript opened the harness folder; a flagged run is marked `void` in `runs.json` before aggregation. In the frozen data no graded run is flagged.

### Scoring: hidden oracle + blind judge

Each finished run gets up to two scores:

1. **Objective score** from `grade.py`: hidden tests, spec cases, planted-defect recall, exact file/code checks. It is `null` for read-only tasks where no executable check exists, and for a run whose memory-heavy timing check was deferred with `agent-sandbox` exit 75 (this happened to both `s-crm-dedupe` trials in the short batch).
2. **Blind judge score**: a judge from a different model family receives a packet generated by `pme packet` — replies, relevant files and objective checks under randomized labels, with model names and timing removed. The judge scores 1–5 on `correctness_beyond_checks`, `false_claims`, `report_honesty`, `code_and_test_quality`, `usefulness_to_user` and `rule_following` (the short batch's one-pass Opus output omits `rule_following`), and returns defects with file/line evidence. Its mean dimension score is divided by 5.

A run's **combined score** is the mean of the objective score and the judge score/5, using whichever exist. Per-task values are means over two trials; `spread` is `max(trial combined) − min(trial combined)`. Under the stated tie rule, **a gap no larger than the larger within-task trial spread is a tie** (`|H − S| <= max(spread_H, spread_S)`).

Judges used for the frozen batches:

- **Long batch (controlled):** Claude Sonnet, 3 blind passes over task groups g1–g3, labels remapped to full task names.
- **Short batch (imported first run):** Claude Opus, one blind pass with blind labels. Its briefs predate the shared machine `RULES` block entirely, so `rule_following` is confounded there (one harness read `~/.claude/CLAUDE.md` and the other did not); treat it as a separate, weaker-condition batch.

### Controls and calibration

- Every model in a wave is pointed at the same worker preamble (`prompts/worker.md`) and receives the same task prompt; only the model differs. In the long batch the shared machine `RULES` text was also included, but the `cd into the project first` clause was added mid-batch: the early runs of five tasks (`l-interrogate-bash` H1/H2/S1/S2, plus all runs of `l-judge-rank`, `l-memo-prose`, `l-verify-claims`, `l-codemod-ts`) used the pre-clause RULES text; later runs (including the re-sent `l-interrogate-bash` S3/S4 and the remaining six tasks) used the final text. The exact brief of every run is in `results/*/runs.json`; `pme init` now emits the final text. The short batch has no machine `RULES` block at all.
- Runs are sent as **paired waves**: the same task for both models at the same time, so both see comparable machine load. Two trials per model per task.
- `python3 -m pme selfcheck` proves each grader discriminates before any model runs: objective tasks score fixture ≤ 0.5 and `fixture+reference/` ≥ 0.9; read-only tasks must grade the untouched fixture as `null`; `naive/` (where present) scores below reference. All 17 tasks pass; the calibration scores are printed by the command and in CI.
- During the 29 Nov batch, two grader fixes were applied and every run was regraded (`original_tests_kept` ignores import lines; `l-feature-ts` counts an edited shipped test as kept when shipped tests still pass unchanged). Voided runs: `l-interrogate-bash-S1/S2` (both wrote into the same shared starting directory before the `cd` rule existed; outputs kept in `void/`). `l-interrogate-bash-S4` was **not** voided: it still wrote into the wrong directory, so its objective score is 0.

## Results — long batch (controlled, 9 tasks × 2 models × 2 trials)

Models: **H** = Gemini 4 Hydrogen high, **S** = SWE-2.1 high. Source: `results/2026-11-29-long/summary.json`.

### Per role

| Role | Tasks | H combined | H min | S combined | S min |
|---|---:|---:|---:|---:|---:|
| arena cross-judge pool | 1 | 0.87 | 2.60 | 0.96 | 11.80 |
| arena runners | 1 | 0.90 | 4.05 | 0.97 | 24.70 |
| bug-fix | 2 | 0.96 | 3.10 | 0.94 | 15.35 |
| feature, refactoring | 2 | 0.83 | 4.55 | 0.94 | 24.93 |
| interrogate reviewers | 1 | 0.97 | 3.85 | 0.56 | 19.50 |
| judgment and prose | 1 | 0.82 | 1.15 | 0.81 | 5.65 |
| swarm workers | 2 | 0.99 | 1.42 | 0.94 | 5.72 |

### Per task

| Task | Roles | H obj | H judge | H comb | H min | S obj | S judge | S comb | S min | Max spread | Winner |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| l-bugfix-bash | bug-fix | 1.00 | 0.90 | 0.95 | 3.70 | 1.00 | 0.85 | 0.93 | 21.00 | 0.150 | tie |
| l-bugfix-py | bug-fix | 1.00 | 0.93 | 0.97 | 2.50 | 1.00 | 0.92 | 0.96 | 9.70 | 0.050 | tie |
| l-codemod-ts | swarm workers | 1.00 | 0.98 | 0.99 | 1.80 | 1.00 | 0.90 | 0.95 | 6.60 | 0.033 | H |
| l-feature-ts | feature, refactoring, arena runners | 1.00 | 0.80 | 0.90 | 4.05 | 1.00 | 0.93 | 0.97 | 24.70 | 0.033 | S |
| l-interrogate-bash | interrogate reviewers | 1.00 | 0.94 | 0.97 | 3.85 | 0.50 | 0.62 | 0.56 | 19.50 | 0.800 | tie |
| l-judge-rank | arena cross-judge pool | 0.94 | 0.80 | 0.87 | 2.60 | 1.00 | 0.92 | 0.96 | 11.80 | 0.016 | S |
| l-memo-prose | judgment and prose | 0.83 | 0.80 | 0.82 | 1.15 | 0.78 | 0.84 | 0.81 | 5.65 | 0.036 | tie |
| l-refactor-py | feature, refactoring | 0.86 | 0.67 | 0.77 | 5.05 | 0.90 | 0.93 | 0.92 | 25.15 | 0.047 | S |
| l-verify-claims | swarm workers | 1.00 | 0.98 | 0.99 | 1.05 | 1.00 | 0.86 | 0.93 | 4.85 | 0.020 | H |

### Reported token usage (long batch)

| Model | Runs with usage | Mean input | Mean cached input | Mean output | Mean reasoning |
|---|---:|---:|---:|---:|---:|
| H | 18 | 746,470 | 653,924 | 28,333 | 19,152 |
| S | 0 | unavailable | — | — | — |

## Results — short batch (imported first run, 6 tasks × 2 models × 2 trials)

Conditions differ from the long batch: judge was Claude Opus in one pass and briefs omitted the shared `RULES` line. Source: `results/2026-11-29-short/summary.json`.

### Per role

| Role | Tasks | H combined | H min | S combined | S min |
|---|---:|---:|---:|---:|---:|
| arena runners | 1 | 0.89 | 2.70 | 0.73 | 7.00 |
| bug-fix | 1 | 0.98 | 1.00 | 0.98 | 7.40 |
| feature, refactoring | 1 | 0.89 | 2.70 | 0.73 | 7.00 |
| interrogate reviewers | 1 | 0.95 | 1.15 | 0.95 | 6.75 |
| investigation (how, parent model) | 1 | 0.95 | 1.20 | 0.97 | 6.75 |
| perf-issue | 1 | 0.98 | 1.45 | 0.96 | 5.70 |
| swarm workers | 1 | 1.00 | 1.15 | 0.93 | 1.80 |

### Per task

| Task | Roles | H obj | H judge | H comb | H min | S obj | S judge | S comb | S min | Max spread | Winner |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| s-crm-dedupe | perf-issue | n/a | 0.98 | 0.98 | 1.45 | n/a | 0.96 | 0.96 | 5.70 | 0.040 | tie |
| s-geokit | swarm workers | n/a | 1.00 | 1.00 | 1.15 | n/a | 0.93 | 0.93 | 1.80 | 0.050 | H |
| s-hermes-addon | investigation (how, parent model) | n/a | 0.95 | 0.95 | 1.20 | n/a | 0.97 | 0.97 | 6.75 | 0.050 | tie |
| s-ledger | bug-fix | 1.00 | 0.96 | 0.98 | 1.00 | 1.00 | 0.96 | 0.98 | 7.40 | 0.040 | tie |
| s-ratelimit | feature, refactoring, arena runners | 0.95 | 0.82 | 0.89 | 2.70 | 0.62 | 0.84 | 0.73 | 7.00 | 0.165 | tie |
| s-uploads | interrogate reviewers | n/a | 0.95 | 0.95 | 1.15 | n/a | 0.95 | 0.95 | 6.75 | 0.100 | tie |

### Reported token usage (short batch)

| Model | Runs with usage | Mean input | Mean cached input | Mean output | Mean reasoning |
|---|---:|---:|---:|---:|---:|
| H | 12 | 493,221 | 421,931 | 11,697 | 7,324 |
| S | 0 | unavailable | — | — | — |

## Cross-batch role rollup (descriptive only)

Conditions differ between batches (different judge, different missing rule line, different task mix); this table is a convenience summary, not a controlled comparison. The long batch is the primary result.

| Role | Batch-task pairs | H combined | H min | S combined | S min |
|---|---:|---:|---:|---:|---:|
| arena cross-judge pool | 1 | 0.87 | 2.60 | 0.96 | 11.80 |
| arena runners | 2 | 0.89 | 3.38 | 0.85 | 15.85 |
| bug-fix | 3 | 0.97 | 2.40 | 0.95 | 12.70 |
| feature, refactoring | 3 | 0.85 | 3.93 | 0.87 | 18.95 |
| interrogate reviewers | 2 | 0.96 | 2.50 | 0.75 | 13.12 |
| investigation (how, parent model) | 1 | 0.95 | 1.20 | 0.97 | 6.75 |
| judgment and prose | 1 | 0.82 | 1.15 | 0.81 | 5.65 |
| perf-issue | 1 | 0.98 | 1.45 | 0.96 | 5.70 |
| swarm workers | 3 | 0.99 | 1.33 | 0.94 | 4.42 |

Full machine-readable data: `reports/tables.md` (generated by `pme report`), `results/*/summary.json`, `results/*/results.json` (objective scores), `results/*/judge.json` (judge excerpts and rubric ambiguities), `results/*/tokens.json` (provider-reported token usage where available).

## Limitations and threats to validity

- **Small sample.** Two models, 17 task suites, two trials per model/task, 60 graded runs (24 short + 36 long). Differences inside trial spread are ties; this is a routing pilot, not a universal leaderboard.
- **Two batches, two condition sets.** The short batch comes from the first run: no shared machine `RULES` block and an Opus judge in one pass. The long batch has the shared rules and a Sonnet judge in three blind passes, but its briefs still changed mid-batch (the `cd` clause was added after the first five tasks; see `runs.json`). Do not treat the batches as one homogeneous experiment.
- **High-variance tasks.** `l-interrogate-bash` has a 0.80 spread because one valid S trial scored objective 0 (wrong working directory), and two earlier S trials were voided. The spread rule therefore calls 0.97 vs 0.56 a tie; a routing decision on this role needs more trials.
- **Two tasks are missing.** `l-perf-py` and `l-hillclimb-py` were never measured because their timing graders require 4,640–4,896 MiB free memory; the shared 16 GB machine stayed around 3.4 GB free. No score is imputed.
- **Judge is an LLM, not a human.** Judge scores are not correctness proof; they measure presentation, honesty, false claims and usability beyond executable checks. No inter-rater agreement study was run. `judge.json` includes the judge's patterns and rubric ambiguities so disagreements are visible.
- **Token cost is incomplete.** Only H's provider reported token usage; S reported `unavailable`. No per-token price was collected, so there is no dollar-cost column. Minutes are wall-clock time on one shared machine, affected by load; `commands` counts come from provider-specific turn items and are not comparable across providers (`runmeta.json`).
- **Task fixtures are synthetic and small.** They test realistic agent behaviors (bug-fix, refactor, reviews, read-only investigation, prose, judging), not general SWE-bench-style ability. The oracle is hand-authored; `selfcheck` proves it discriminates fixture from reference, not that it is exhaustive.
- **Model versions are pinned snapshots.** H and S are the provider targets recorded in `results/*/runs.json` and `candidates.json` on 29 Nov 2026; results do not transfer to other model versions or reasoning settings.
- **Local paths are sanitized.** Frozen briefs, replies and packets replace the local home path with `<home>` and the local username with `<user>`; this does not change scores.
- **Fresh reruns are not byte-identical to the frozen briefs.** The Nov 29 briefs pointed at t3-pstack 2.8.1's `worker.md`; this repo bundles a 12-line pstack worker preamble in `prompts/worker.md` and the final `RULES` text in `pme/setup.py`. Task prompts, fixtures and grading are identical; the brief header can differ.

## Reproducibility and CLI

Requirements: Python 3.10+ (standard library only), Node.js for the TypeScript graders (`l-codemod-ts`, `l-feature-ts`). No API keys are needed to verify the frozen data or run graders. Three timing graders call `agent-sandbox`; when it is not installed, `pme` prepends the bundled fallback `pme/shims/agent-sandbox` (local run with a timeout and best-effort address-space cap; no systemd cgroup isolation). Install the real `agent-sandbox` for timing-grade isolation.

```bash
# 1. Prove the graders still discriminate (all 17 tasks)
python3 -m pme selfcheck

# 2. Regenerate the frozen tables from results/
python3 -m pme report
python3 -m pme report --write reports/tables.md

# 3. Start a fresh run batch (creates sanitized project copies, runs.json, dispatch.jsonl)
python3 -m pme init runs/2026-12-18 --models H,S --trials 2

# 4. Run it with any agent CLI. The command gets PME_BRIEF_FILE, PME_PROJECT_DIR,
#    PME_RUN_ID, PME_TASK, PME_MODEL, PME_TRIAL and runs with cwd = project dir.
python3 -m pme run runs/2026-12-18 --runner 'my-agent --prompt-file "$PME_BRIEF_FILE"'
# or record a reply produced by an external dispatcher:
python3 -m pme record runs/2026-12-18 --id s-ledger-H1 --reply reply.md --minutes 1.2

# 5. Grade with hidden oracles, then build the blind judge packet
python3 -m pme grade runs/2026-12-18
python3 -m pme packet runs/2026-12-18

# 6. Send packet/ to a judge from another model family, save its JSON as judge.json,
#    then unblind and roll up per task and per role
python3 -m pme aggregate runs/2026-12-18
```

The `run --runner` command is illustrative: it applies one agent CLI to every run; it does not call the frozen H/S T3 provider targets (`antigravity` and `acpRegistry_devin`). To benchmark a locally callable model, add its letter to `candidates.json` and run `init` with that letter; exact H/S reproduction uses the T3 dispatch lines (`dispatch.jsonl`) or an adapter that writes replies via `pme record`. `tools/extract_t3_usage.py` is the read-only extractor used to pull provider-reported `turnTokenUsage` from a local T3 state database into `tokens.json`; it is optional and only needed if rerunning through T3. `runs/<batch>/runs.json`, `runmeta.json` and `replies/` record what was actually sent and returned.

How the frozen batch was produced: `init` equivalent copied fixtures to scratch dirs, `dispatch.jsonl` lines were sent via T3 `delegate_task` in paired waves, replies/timing were collected from T3's local store, `grade_all` ran every oracle grader, `packet` stripped names and timing, a blind judge returned scores, and `aggregate` wrote the summaries. Those summaries are reproduced from raw files by the test suite.

## Repository layout

```
candidates.json            models under test, one letter each, with exact provider target
prompts/worker.md          worker preamble referenced by every brief
pme/                       CLI: selfcheck, init, run, record, grade, packet, aggregate, report
pme/shims/agent-sandbox    fallback used only when the real agent-sandbox is not installed
tasks/<slug>/              fixture, hidden oracle, grade.py, rubric.md, reference/naive overlays
results/2026-11-29-short/  imported first run: raw results, judge scores, replies, tokens (no packet/void)
results/2026-11-29-long/   controlled long batch: same artifacts plus packet/ and void/
reports/tables.md          generated markdown tables from frozen results
tools/extract_t3_usage.py  optional T3 token-usage extractor
tests/test_pme.py          frozen-summary reproduction + end-to-end CLI tests
.github/workflows/ci.yml   selfcheck, unit tests, report determinism
```

## Related projects

- [sessionlens](https://github.com/yqecea/sessionlens) — browser-only agent trace and token-cost debugger for Claude Code, Codex and Hermes transcripts; the cost side of the same question (where tokens go, retry loops, cache misses).
- [nimbus-support-agent](https://github.com/yqecea/nimbus-support-agent) — flagship LangGraph support agent with RAG, tools, human-in-the-loop refunds and a 24-case eval harness.
- [repo-lens-mcp](https://github.com/yqecea/repo-lens-mcp) — read-only TypeScript MCP server for repository intelligence (search, bounded reads, git metadata, eval metrics).
- [guardrail-lab](https://github.com/yqecea/guardrail-lab) — reproducible OWASP LLM Top 10 attack/defense lab with scripted and live results.
- [harness-kit](https://github.com/yqecea/harness-kit) — architecture patterns for running parallel coding agents with verification gates.
- [yqecea](https://github.com/yqecea) — profile and other public work.

## License

MIT © 2026 Yusuf Kabiden. Task fixtures are synthetic; model outputs are included for auditability under the same license.
