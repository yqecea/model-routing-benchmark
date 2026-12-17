Implemented retries, lease-expiry reconciliation, stale-lease protection, dead-letter handling, legacy log compatibility, and CLI support as specified in [README.md](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/README.md).

### Changes
- **Types, errors, and exports** ([types.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/src/types.ts), [errors.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/src/errors.ts), [index.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/src/index.ts)):
  - Replaced `'failed'` with `'dead'` in `JobStatus` / `JOB_STATUSES`.
  - Added `RetryOptions`, `EnqueueOptions.maxAttempts`, and `JobRecord` fields `attempts`, `maxAttempts`, and `deadAt`.
  - Added `StaleLeaseError` (subclass of `JobStateError`) and `PermanentError`, both exported from [index.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/src/index.ts).
- **Queue retry, lease, and dead-letter mechanics** ([queue.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/src/queue.ts)):
  - Added `QueueOptions.retry` (`{ maxAttempts: 3, baseDelayMs: 1_000, maxDelayMs: 60_000 }` defaults) and per-job `maxAttempts` storage at `enqueue` time.
  - `claim` increments `attempts`; `fail` retries with exponential backoff `min(maxDelayMs, baseDelayMs * 2 ** (n - 1))` while `n < maxAttempts` and error is not `PermanentError`, otherwise moves to `dead` with `deadAt = now`.
  - Expired leases (`lease.expiresAt <= now`) are reconciled into a failed attempt at `lease.expiresAt` with `'lease expired'` on `get`, `list`, `stats`, `deadLetters`, `claim`, `requeue`, and `enqueue` (`dedupeKey` checks).
  - `complete`, `fail`, and `extend` validate the lease token, `'running'` status, and expiry before mutating state, throwing `StaleLeaseError` without writing on stale/expired/taken-over/finished leases.
  - Added `deadLetters()` (ordered by `deadAt` then `id`) and `requeue(id)` (`queued`, `attempts: 0`, `runAt: now`, cleared `error`/`deadAt`).
- **Worker** ([worker.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/src/worker.ts)):
  - Added 1-based `attempt` to `JobContext` and routed handler errors to `fail` while keeping `complete` outside the handler `try/catch`.
- **Legacy logs, formatting, and CLI** ([store.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/src/store.ts), [format.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/src/format.ts), [cli.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/src/cli.ts)):
  - `FileStore` loads old `failed` records as `dead` with `deadAt = finishedAt` and defaults missing `attempts` to `1` for `running` and `0` otherwise; `Queue` supplies `retry.maxAttempts` for records missing `maxAttempts`.
  - Added `deadTable` and updated `jobDetail` in [format.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/src/format.ts); added `dead` and `requeue ID` commands (and `JobStateError` handling) in [cli.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/src/cli.ts).
- **Tests** ([queue.test.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/tests/queue.test.ts), [store.test.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/tests/store.test.ts), [worker.test.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/tests/worker.test.ts), [cli.test.ts](file://<home>/.t3/scratch/2026-11-29-jobq-f00f99/jobq/tests/cli.test.ts)):
  - Added 10 new tests covering backoff/capping, `maxAttempts` persistence, `PermanentError`, expired lease reconciliation across readers and `dedupeKey`, `StaleLeaseError` on expired/taken-over/finished leases, `deadLetters`/`requeue`, `FileStore` legacy logs, `Worker` `ctx.attempt` and slow takeover, and CLI `stats`/`dead`/`requeue`.

### Design Decisions
- **Stale-lease checks do not reconcile before throwing**: `complete`, `fail`, and `extend` check `#validLease` without persisting an expiry transition so a stale call strictly changes nothing in the store, while subsequent `get`/`list`/`stats`/`deadLetters`/`claim` calls still reconcile and persist the expired transition once.
- **Separate `try/catch` for handler vs `complete` in `Worker.runOnce`**: Only handler exceptions are passed to `queue.fail`; a `StaleLeaseError` thrown by `queue.complete` propagates directly instead of being caught and passed back into `queue.fail`.
- **Clearing optional fields with property deletion (`omitFields`)**: Rather than leaving `{ lease: undefined, error: undefined }`, cleared properties are deleted so `MemoryStore` (`structuredClone`) and `FileStore` (JSON serialization) produce identical object shapes.
- **Two-stage legacy normalization**: `FileStore` converts `failed` -> `dead` and missing `attempts` on load, while `Queue` fills missing `maxAttempts` from `this.retry.maxAttempts` because `FileStore` is constructed independently of `Queue` retry defaults.

### Verification
- `node src/cli.ts --help`: exited 0.
- `node --test tests/*.test.ts`: 25/25 passed (0 failed, 0 skipped).