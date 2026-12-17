# jobq

Small persistent job queue used by the image-resize and invoice workers. TypeScript run directly by
Node (type stripping, Node 24+), no dependencies, no build step.

- `src/queue.ts`: `Queue` with `enqueue`, `claim`, `complete`, `fail`, `extend`, `get`, `list`, `stats`.
- `src/store.ts`: `MemoryStore` and `FileStore` (append-only JSON-lines log, last line per id wins).
- `src/worker.ts`: `Worker` maps job types to handlers and runs claimed jobs.
- `src/cli.ts`: `node src/cli.ts --data jobs.jsonl <enqueue|list|show|stats|compact>`; `--now MS` fixes the clock.

A claim gives the worker a lease (`leaseMs`, default 30 s). A worker that dies leaves the job
`running` with an expired lease, and the next claim picks it up again.

Tests: `npm test` (or `node --test tests/*.test.ts`).

## Retries and dead letters (to build)

Today a handler error marks the job `failed` and nothing ever runs it again. Invoices failing on a
flaky mail server need retries, and jobs that keep failing need a place we can look at and re-run.

**Attempts.** Every claim of a job is one attempt. A job may be attempted at most `maxAttempts` times
in total, the first run included. The default comes from `new Queue(store, { retry: { maxAttempts,
baseDelayMs, maxDelayMs } })` (defaults 3, 1000, 60000). `enqueue(type, payload, { maxAttempts })`
overrides it for one job; the value is stored with the job, so later changes to the queue default do
not affect jobs already enqueued. A job record shows `attempts` (claims so far) and `maxAttempts`.

**Failing.** `fail(lease, error)` after attempt `n`:
- if `n < maxAttempts` and the error is not a `PermanentError`, the job goes back to `queued` with
  `runAt = now + min(maxDelayMs, baseDelayMs * 2 ** (n - 1))` and `error` set to the error's message;
- otherwise it is dead: status `dead`, `deadAt = now`, `error` set. `PermanentError` (exported from
  `src/index.ts`) means "retrying cannot help", for example an invoice for a deleted customer.
The `failed` status goes away; `dead` replaces it everywhere (`stats()`, `list`, the CLI).

**Lost workers.** A running job whose lease expired counts as a failed attempt with the error
`lease expired`, failing at the moment the lease expired (`lease.expiresAt`): it is retried with the
backoff above counted from that moment, or is dead with `deadAt = lease.expiresAt` when it was the
last attempt. `get`, `list`, `stats`, `deadLetters` and `claim` all see this, whether or not anything
has been claimed since.

**Stale leases.** Once a lease has expired, or its job was claimed again or finished, the old lease is
stale: `complete`, `fail` and `extend` with it throw `StaleLeaseError` (a subclass of `JobStateError`,
exported from `src/index.ts`) and change nothing. A slow worker must never overwrite the outcome of
the worker that took over its job.

**Dead letters.** `deadLetters()` returns the dead jobs, oldest `deadAt` first (ties by id).
`requeue(id)` gives a dead job a fresh start: `queued`, `attempts` 0, `runAt` now, `error` and
`deadAt` cleared. Requeueing a job that is not dead throws `JobStateError`; an unknown id throws
`UnknownJobError`.

**Handlers.** The worker passes the handler's error to `fail`. `JobContext` gains `attempt`, the
1-based number of the current attempt.

**Old logs.** `FileStore` logs written by the current version must keep working: records without
`attempts` have made 0 attempts (1 if they are `running`), records without `maxAttempts` use the queue
default, and a `failed` record loads as `dead` with `deadAt` = its `finishedAt`.

**CLI.** `stats` prints `dead=` instead of `failed=`; `dead` lists the dead letters (id, type,
attempts, error); `requeue ID` requeues one and prints its id.
