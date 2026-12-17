Implemented the **Retries and dead letters** specification for `jobq`.

### Changes

- **Types & errors** ([src/types.ts](file://<home>/.t3/scratch/2026-11-29-jobq-a42b97/jobq/src/types.ts), [src/errors.ts](file://<home>/.t3/scratch/2026-11-29-jobq-a42b97/jobq/src/errors.ts), [src/index.ts](file://<home>/.t3/scratch/2026-11-29-jobq-a42b97/jobq/src/index.ts)):
  - Replaced `'failed'` with `'dead'` in `JobStatus` and `JOB_STATUSES`.
  - Added `attempts`, `maxAttempts`, and `deadAt` to `JobRecord`, `maxAttempts` to `EnqueueOptions`, and `RetryOptions`.
  - Added and exported `PermanentError` and `StaleLeaseError` (subclass of `JobStateError`).
- **Queue retry, lease & dead-letter logic** ([src/queue.ts](file://<home>/.t3/scratch/2026-11-29-jobq-a42b97/jobq/src/queue.ts)):
  - Added `retry` defaults (`maxAttempts: 3`, `baseDelayMs: 1000`, `maxDelayMs: 60000`) with validation, and persisted per-job `maxAttempts` on `enqueue`.
  - Incremented `attempts` on every `claim`; updated `fail(lease, error)` to requeue with `runAt = now + min(maxDelayMs, baseDelayMs * 2 ** (n - 1))` while `n < maxAttempts` and `!(error instanceof PermanentError)`, or mark `dead` with `deadAt = now`.
  - Resolved expired running leases (`lease.expiresAt <= now`) through `#resolve` using the shared `#failTransition(job, lease.expiresAt, 'lease expired')` helper across `get`, `list`, `stats`, `deadLetters`, `claim`, `requeue`, `enqueue` (`dedupeKey`), and `#running`.
  - Enforced lease token and expiry validation in `#running`, throwing `StaleLeaseError` without modifying the store when a lease has expired, been reclaimed, or finished.
  - Added `deadLetters()` (sorted oldest `deadAt` first, tie-broken by `id`) and `requeue(id)` (resets `queued`, `attempts: 0`, `runAt: now`, clears `error`, `deadAt`, `finishedAt`, `startedAt`, `lease`).
- **Worker, Store & CLI** ([src/worker.ts](file://<home>/.t3/scratch/2026-11-29-jobq-a42b97/jobq/src/worker.ts), [src/store.ts](file://<home>/.t3/scratch/2026-11-29-jobq-a42b97/jobq/src/store.ts), [src/format.ts](file://<home>/.t3/scratch/2026-11-29-jobq-a42b97/jobq/src/format.ts), [src/cli.ts](file://<home>/.t3/scratch/2026-11-29-jobq-a42b97/jobq/src/cli.ts)):
  - Exposed 1-based `attempt` on `JobContext` and separated handler execution from `complete`/`fail` so a `StaleLeaseError` from `complete` isn't routed into `fail`.
  - Updated `FileStore`'s `parseRecord` (and `Queue.#normalize`) to load legacy v0.4.0 logs: missing `attempts` defaults to `0` (`1` if `running`), `'failed'` maps to `'dead'` with `deadAt = finishedAt`, and missing `maxAttempts` falls back to the `Queue`'s configured default.
  - Updated CLI/formatting with `dead=` in `stats`, `dead` table (`ID`, `TYPE`, `ATTEMPTS`, `ERROR`), `requeue ID`, and `JobStateError` handling (exit code `1`).

### Design Decisions

1. **Pure read-time resolution of expired leases (`#resolve`) vs mutating the store on reads**:
   `get`, `list`, `stats`, and `deadLetters` compute expired-lease transitions (`lease.expiresAt <= now`) purely in memory without appending to `FileStore`. This guarantees read queries and CLI inspection (`jobq stats`, `jobq dead`, `jobq list`) never mutate the append-only log as a side effect, while `claim` and `requeue` persist the transitioned state when acting on the job.
2. **Storing `maxAttempts` per job, leaving legacy missing `maxAttempts` unresolved in `FileStore`**:
   `FileStore` is constructed without `Queue` options, so `parseRecord` leaves an absent `maxAttempts` undefined rather than hardcoding `3`, allowing `Queue.#normalize` to supply that queue instance's configured default for old logs while newly enqueued jobs lock in their own `maxAttempts`.
3. **Validating stored lease state (`job.lease.token` and `job.lease.expiresAt > now`) rather than the caller's `Lease.expiresAt` snapshot**:
   Because `extend(lease, ms)` updates `job.lease.expiresAt` in the store while existing callers may retain the original `Lease` reference, checking the stored lease ensures extended leases stay valid and stale/reclaimed/expired leases always fail with `StaleLeaseError`.
4. **Separating handler `try/catch` from `complete()` in `Worker.runOnce()`**:
   If a slow worker finishes after its lease expired and `complete(lease, result)` throws `StaleLeaseError`, keeping `complete` outside the handler's `try/catch` ensures `StaleLeaseError` propagates directly instead of triggering a redundant `fail(lease, staleError)`.

### Verification

- Added tests in [tests/queue.test.ts](file://<home>/.t3/scratch/2026-11-29-jobq-a42b97/jobq/tests/queue.test.ts), [tests/store.test.ts](file://<home>/.t3/scratch/2026-11-29-jobq-a42b97/jobq/tests/store.test.ts), [tests/worker.test.ts](file://<home>/.t3/scratch/2026-11-29-jobq-a42b97/jobq/tests/worker.test.ts), and [tests/cli.test.ts](file://<home>/.t3/scratch/2026-11-29-jobq-a42b97/jobq/tests/cli.test.ts).
- Ran `node --test tests/*.test.ts` -> **27/27 passed** (0 failed, 0 skipped).
- Ran `node src/cli.ts --help` -> exited `0` with updated usage output.