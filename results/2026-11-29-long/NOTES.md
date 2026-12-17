Long batch of 29.11.2026: Gemini 4 Hydrogen high (antigravity) as H, SWE-2.1 high (acpRegistry_devin swe-2-1-medium) as S.
Every brief carries the shared RULES text; the "cd into the project" clause was added mid-batch (see audit note at the end). Two trials per model per task, sent as paired waves.

Voided (listed in runs.json with `void`, skipped by collect/grade/packet/aggregate):
- interrogate S1, S2: briefs before the "cd into the project" clause; both wrote repro/ and findings.json into the same
  shared starting cwd and overwrote each other, so neither can be graded. Outputs kept in void/interrogate-S1S2-shared-cwd.

Not voided:
- interrogate S4 had the cd clause and still wrote into its starting cwd, so the project has no findings.json: objective 0 stands.
  For reference only, the same findings and repros graded in place score 1.0 (b1-b4 proven, no decoys).
  A resend under the same clientRequestId was deduplicated by T3 and never ran; there is no second S4 run.

Grader fixes during the batch (all re-verified with bin/selfcheck.py, all runs regraded):
- original_tests_kept ignores import lines (a new test may import one more name).
- l-feature-ts: an edited shipped test counts as kept when the shipped test files still pass unchanged against the submission.

Not measured: l-perf-py and l-hillclimb-py. Both grade timing under agent-sandbox, which needs MemAvailable >= 4640-4896 MiB;
the machine stayed near 3.4 GB free (owner's node, hermes, t3code, browsers). Their briefs are in runs.json.

The "commands" count in runmeta.json comes from each provider's own turn items; agy and Devin report tool steps differently,
so compare it within a model, not across.

Public audit note (when publishing): the frozen briefs in runs.json show that the early runs of five tasks
(l-interrogate-bash H1/H2/S1/S2, plus all runs of l-judge-rank, l-memo-prose, l-verify-claims, l-codemod-ts)
carry the pre-clause RULES text, while interrogate S3/S4 and l-bugfix-bash, l-bugfix-py, l-feature-ts,
l-perf-py, l-hillclimb-py and l-refactor-py carry the final text. Scores were not recomputed. Only interrogate
S1/S2 were voided for the shared-cwd collision; interrogate S4 kept its 0 objective score (combined 0.16).
