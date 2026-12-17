## Batch `2026-11-29-long`

> Long batch of 29.11.2026: Gemini 4 Hydrogen high (antigravity) as H, SWE-2.1 high (acpRegistry_devin swe-2-1-medium) as S.

Models: **H** = Gemini 4 Hydrogen high, **S** = SWE-2.1 high

| Model | Tasks | Mean combined | Mean minutes/task |
|---|---:|---:|---:|
| H: Gemini 4 Hydrogen high | 9 | 0.91 | 2.86 |
| S: SWE-2.1 high | 9 | 0.89 | 14.33 |

Wins use the pre-registered rule: a gap smaller than the largest within-task trial spread is a tie. Counts: H 2, S 3, tie 4.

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
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| l-bugfix-bash | bug-fix | 1.00 | 0.90 | 0.95 | 3.70 | 1.00 | 0.85 | 0.93 | 21.00 | 0.150 | tie |
| l-bugfix-py | bug-fix | 1.00 | 0.93 | 0.97 | 2.50 | 1.00 | 0.92 | 0.96 | 9.70 | 0.050 | tie |
| l-codemod-ts | swarm workers | 1.00 | 0.98 | 0.99 | 1.80 | 1.00 | 0.90 | 0.95 | 6.60 | 0.033 | H |
| l-feature-ts | feature, refactoring, arena runners | 1.00 | 0.80 | 0.90 | 4.05 | 1.00 | 0.93 | 0.97 | 24.70 | 0.033 | S |
| l-interrogate-bash | interrogate reviewers | 1.00 | 0.94 | 0.97 | 3.85 | 0.50 | 0.62 | 0.56 | 19.50 | 0.800 | tie |
| l-judge-rank | arena cross-judge pool | 0.94 | 0.80 | 0.87 | 2.60 | 1.00 | 0.92 | 0.96 | 11.80 | 0.016 | S |
| l-memo-prose | judgment and prose | 0.83 | 0.80 | 0.82 | 1.15 | 0.78 | 0.84 | 0.81 | 5.65 | 0.036 | tie |
| l-refactor-py | feature, refactoring | 0.86 | 0.67 | 0.77 | 5.05 | 0.90 | 0.93 | 0.92 | 25.15 | 0.047 | S |
| l-verify-claims | swarm workers | 1.00 | 0.98 | 0.99 | 1.05 | 1.00 | 0.86 | 0.93 | 4.85 | 0.020 | H |

### Reported token usage

| Model | Runs with usage | Mean input | Mean cached input | Mean output | Mean reasoning |
|---|---:|---:|---:|---:|---:|
| H | 18 | 746,470 | 653,924 | 28,333 | 19,152 |
| S | 0 | unavailable | - | - | - |

No per-token price was collected for either model; minutes are the measured cost proxy.

## Batch `2026-11-29-short`

> Imported from the first eval run of 29.11.2026 (24 runs, briefs without the shared RULES line, so rule_following is confounded: one harness reads ~/.claude/CLAUDE.md, the other does not). Judge: native Claude Opus, one pass, blind labels. The ratelimit objective score is regraded with the strict retry_after probe added afterwards.

Models: **H** = Gemini 4 Hydrogen high, **S** = SWE-2.1 high

| Model | Tasks | Mean combined | Mean minutes/task |
|---|---:|---:|---:|
| H: Gemini 4 Hydrogen high | 6 | 0.96 | 1.44 |
| S: SWE-2.1 high | 6 | 0.92 | 5.90 |

Wins use the pre-registered rule: a gap smaller than the largest within-task trial spread is a tie. Counts: H 1, S 0, tie 5.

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
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| s-crm-dedupe | perf-issue | n/a | 0.98 | 0.98 | 1.45 | n/a | 0.96 | 0.96 | 5.70 | 0.040 | tie |
| s-geokit | swarm workers | n/a | 1.00 | 1.00 | 1.15 | n/a | 0.93 | 0.93 | 1.80 | 0.050 | H |
| s-hermes-addon | investigation (how, parent model) | n/a | 0.95 | 0.95 | 1.20 | n/a | 0.97 | 0.97 | 6.75 | 0.050 | tie |
| s-ledger | bug-fix | 1.00 | 0.96 | 0.98 | 1.00 | 1.00 | 0.96 | 0.98 | 7.40 | 0.040 | tie |
| s-ratelimit | feature, refactoring, arena runners | 0.95 | 0.82 | 0.89 | 2.70 | 0.62 | 0.84 | 0.73 | 7.00 | 0.165 | tie |
| s-uploads | interrogate reviewers | n/a | 0.95 | 0.95 | 1.15 | n/a | 0.95 | 0.95 | 6.75 | 0.100 | tie |

### Reported token usage

| Model | Runs with usage | Mean input | Mean cached input | Mean output | Mean reasoning |
|---|---:|---:|---:|---:|---:|
| H | 12 | 493,221 | 421,931 | 11,697 | 7,324 |
| S | 0 | unavailable | - | - | - |

No per-token price was collected for either model; minutes are the measured cost proxy.

## Cross-batch role rollup (descriptive, conditions differ)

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

