Imported from the first eval run of 29.11.2026 (24 runs, briefs without the shared RULES line, so rule_following is confounded: one harness reads ~/.claude/CLAUDE.md, the other does not). Judge: native Claude Opus, one pass, blind labels. The ratelimit objective score is regraded with the strict retry_after probe added afterwards.

Public audit note: the one-pass Opus judge output omits the rule_following dimension for all 24 runs. Both s-crm-dedupe trials have objective score null because the 20k timing check was deferred with agent-sandbox exit 75; their combined score is judge-only.
