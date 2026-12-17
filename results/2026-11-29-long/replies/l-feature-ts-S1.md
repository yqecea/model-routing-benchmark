Implemented the README’s “Retries and dead letters” contract in `<home>/.t3/scratch/2026-11-29-jobq-55b5bd/jobq`.

## What changed

- Job state now uses `dead` instead of `failed`, with `attempts`, `maxAttempts`, and `deadAt` in the job record. [src/types.ts:1](<home>/.t3/scratch/2026-11-29-jobq-55b5bd/jobq/src/types.ts:1)
- Added exported `PermanentError` and `StaleLeaseError`. [src/errors.ts:22](<home>/.t3/scratch/2026-11-29-jobq-55b5bd/jobq/src/errors.ts:22)
- `Queue` now supports retry defaults, per-job `maxAttempts`, capped exponential backoff, lazy expired-lease reconciliation, stale-lease protection, `deadLetters()`, and `requeue()`. [src/queue.ts:60](<home>/.t3/scratch/2026-11-29-jobq-55b5bd/jobq/src/queue.ts:60)
- Failure transitions are centralized in one state-transition helper. [src/queue.ts:204](<home>/.t3/scratch/2026-11-29-jobq-55b5bd/jobq/src/queue.ts:204)
- `FileStore` migrates old logs at the boundary. Missing `attempts` is filled, missing `maxAttempts` remains governed by the queue default, and old `failed` records become `dead`. [src/store.ts:87](<home>/.t3/scratch/2026-11-29-jobq-55b5bd/jobq/src/store.ts:87)
- Handlers receive the 1-based `ctx.attempt`. Worker settlement errors are no longer misclassified as handler errors. [src/worker.ts:7](<home>/.t3/scratch/2026-11-29-jobq-55b5bd/jobq/src/worker.ts:7)
- Added the `dead` and `requeue` CLI commands and `dead=` stats. [src/cli.ts:77](<home>/.t3/scratch/2026-11-29-jobq-55b5bd/jobq/src/cli.ts:77)
- Updated the README from a to-do specification into operating documentation. [README.md:18](<home>/.t3/scratch/2026-11-29-jobq-55b5bd/jobq/README.md:18)

## Design decisions

| Decision | Chosen shape | Rejected alternative |
|---|---|---|
| Expired leases | Persist the failure transition lazily when queue state is observed | Deriving it as a read-only view every time |
| Dead letters | A terminal `dead` status on the same job record | A separate dead-letter table or queue |
| Legacy `maxAttempts` | Keep it absent in storage and apply the current queue default when read | Rewriting old records with a default they never chose |
| Lease ownership | The lease token owns the job. Expiry, token mismatch, or a finished job makes use stale | Comparing the whole lease snapshot, which would make extension create a different lease |

The lazy reconciliation writes the transition once using `lease.expiresAt` as the failure time. A crash before or after that write is safe because the next reader can reconcile the same expired lease again. Stale `complete`, `fail`, and `extend` calls do not write anything.

A successful completion clears a prior retry error. A dead job records both `deadAt` and terminal `finishedAt`. Requeue resets attempts and clears the prior execution state.

## Important invoice limitation

This is still at-least-once delivery. If a worker sends an invoice and then dies before `complete()`, the retry can send it again. The queue now prevents a slow worker from overwriting the replacement worker’s outcome, but it cannot retract an external side effect. The invoice sender still needs idempotency, normally using `jobId` as the idempotency key.

## Verification

- Failing receipt before implementation. `node --test tests/queue.test.ts tests/worker.test.ts tests/store.test.ts tests/cli.test.ts` exited 1 because `PermanentError` and `dead=0` did not exist. `witness` is not on PATH here, so I used this direct output as the failure receipt.
- `npm test` exited 0. 30 tests passed on Node v26.8.1.
- `<home>/.nvm/versions/node/v24.12.0/bin/node --test tests/*.test.ts` exited 0. 30 tests passed on Node v24.12.0.
- Real CLI check on Node 24 exited 0. `dead` printed the dead invoice, `requeue job_0001` printed `job_0001`, and `stats` printed `queued=1 running=0 done=0 dead=0`.
- I also tried a global `tsc --noEmit` check. It exited 2 because this dependency-free repo has no `@types/node`, so the compiler could not resolve `node:*` modules. I did not count it as verification.

Throughput checkpoint. No fan-out was used. This ran as one leaf worker because the queue, store, worker, and CLI changes share one lifecycle state machine.

Principles applied. Foundational Thinking fixed the job record shape before logic. Model the Domain put retry and death transitions in one state-transition path. Type System Discipline kept legacy storage shape separate through `StoredJobRecord`. Make Operations Idempotent shaped lease reconciliation around durable evidence. Test Behavior, Not Implementation shaped the public API and CLI tests. Prove It Works shaped the Node 24 CLI check. Laziness Protocol kept dead letters as a filtered status rather than a second store.
