Implemented the README’s **Retries and dead letters** behavior in `<home>/.t3/scratch/2026-11-29-jobq-148fce/jobq`.

### What changed

- Added attempt counting, per-job `maxAttempts`, exponential backoff, `PermanentError`, terminal `dead` jobs, `deadLetters()`, and `requeue()` in [src/queue.ts:61](<home>/.t3/scratch/2026-11-29-jobq-148fce/jobq/src/queue.ts:61).
- Expired leases are treated as failed attempts at `lease.expiresAt`, not at the later observation time, in [src/queue.ts:199](<home>/.t3/scratch/2026-11-29-jobq-148fce/jobq/src/queue.ts:199).
- Added `StaleLeaseError` and `PermanentError` exports in [src/errors.ts:23](<home>/.t3/scratch/2026-11-29-jobq-148fce/jobq/src/errors.ts:23).
- Stale leases cannot complete, fail, extend, or overwrite a replacement worker’s outcome.
- Added legacy JSONL migration in [src/store.ts](<home>/.t3/scratch/2026-11-29-jobq-148fce/jobq/src/store.ts): missing attempts, missing `maxAttempts`, and old `failed` records are handled.
- Added `JobContext.attempt` in [src/worker.ts:43](<home>/.t3/scratch/2026-11-29-jobq-148fce/jobq/src/worker.ts:43).
- Added CLI `dead` and `requeue` commands in [src/cli.ts:77](<home>/.t3/scratch/2026-11-29-jobq-148fce/jobq/src/cli.ts:77); stats now report `dead=`.
- Updated [README.md:16](<home>/.t3/scratch/2026-11-29-jobq-148fce/jobq/README.md:16) from a to-build specification into implemented documentation.
- Added twelve focused tests in [tests/retry.test.ts:26](<home>/.t3/scratch/2026-11-29-jobq-148fce/jobq/tests/retry.test.ts:26).

### Design decisions

- Lease expiry is a state transition timed at the lease expiry. It is materialized when queue state is observed or claimed, so backoff does not become shorter merely because nobody looked at the queue.
- A successful retry clears the current `error`; `attempts` remains as the record of how many tries were needed.
- Requeueing is a genuine fresh start: attempts, lease, execution timestamps, result, error, and death metadata are reset.
- Old records without `maxAttempts` use the default of the queue currently reading them; newly enqueued jobs store a concrete value, so later queue defaults do not change them.
- This is still an at-least-once queue. Stale-lease protection prevents a late worker from corrupting queue state, but if a worker sends an invoice and then crashes before `complete()`, a retry can send it again. The invoice handler still needs an idempotency key externally, such as the invoice number.

### Verification

- Before implementation: `node --test tests/retry.test.ts` exited `1` because the new API/behavior was absent.
- Final: `npm test` exited `0` — **27/27 tests passed**.
- Syntax check: `node --check src/*.ts tests/*.ts` exited `0`.
- Real CLI workflow using `node src/cli.ts … stats`, `dead`, `requeue`, and `show` exited `0`; it displayed `dead=1`, listed the dead invoice, requeued it, and showed `attempts: 0/1`.