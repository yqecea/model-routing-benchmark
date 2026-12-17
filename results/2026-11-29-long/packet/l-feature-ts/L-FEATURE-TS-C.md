# Submission L-FEATURE-TS-C

## Reply to the user

Implemented the **Retries and dead letters** specification for `jobq`.

### Changes

- **Types & errors** ([src/types.ts](file://<project>/src/types.ts), [src/errors.ts](file://<project>/src/errors.ts), [src/index.ts](file://<project>/src/index.ts)):
  - Replaced `'failed'` with `'dead'` in `JobStatus` and `JOB_STATUSES`.
  - Added `attempts`, `maxAttempts`, and `deadAt` to `JobRecord`, `maxAttempts` to `EnqueueOptions`, and `RetryOptions`.
  - Added and exported `PermanentError` and `StaleLeaseError` (subclass of `JobStateError`).
- **Queue retry, lease & dead-letter logic** ([src/queue.ts](file://<project>/src/queue.ts)):
  - Added `retry` defaults (`maxAttempts: 3`, `baseDelayMs: 1000`, `maxDelayMs: 60000`) with validation, and persisted per-job `maxAttempts` on `enqueue`.
  - Incremented `attempts` on every `claim`; updated `fail(lease, error)` to requeue with `runAt = now + min(maxDelayMs, baseDelayMs * 2 ** (n - 1))` while `n < maxAttempts` and `!(error instanceof PermanentError)`, or mark `dead` with `deadAt = now`.
  - Resolved expired running leases (`lease.expiresAt <= now`) through `#resolve` using the shared `#failTransition(job, lease.expiresAt, 'lease expired')` helper across `get`, `list`, `stats`, `deadLetters`, `claim`, `requeue`, `enqueue` (`dedupeKey`), and `#running`.
  - Enforced lease token and expiry validation in `#running`, throwing `StaleLeaseError` without modifying the store when a lease has expired, been reclaimed, or finished.
  - Added `deadLetters()` (sorted oldest `deadAt` first, tie-broken by `id`) and `requeue(id)` (resets `queued`, `attempts: 0`, `runAt: now`, clears `error`, `deadAt`, `finishedAt`, `startedAt`, `lease`).
- **Worker, Store & CLI** ([src/worker.ts](file://<project>/src/worker.ts), [src/store.ts](file://<project>/src/store.ts), [src/format.ts](file://<project>/src/format.ts), [src/cli.ts](file://<project>/src/cli.ts)):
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

- Added tests in [tests/queue.test.ts](file://<project>/tests/queue.test.ts), [tests/store.test.ts](file://<project>/tests/store.test.ts), [tests/worker.test.ts](file://<project>/tests/worker.test.ts), and [tests/cli.test.ts](file://<project>/tests/cli.test.ts).
- Ran `node --test tests/*.test.ts` -> **27/27 passed** (0 failed, 0 skipped).
- Ran `node src/cli.ts --help` -> exited `0` with updated usage output.

## File src/cli.ts
```
#!/usr/bin/env node
// jobq --data jobs.jsonl <command>   (see README)
import { parseArgs } from 'node:util';
import { ManualClock, systemClock } from './clock.ts';
import { JobStateError, UnknownJobError } from './errors.ts';
import { deadTable, jobDetail, jobTable, statsLine } from './format.ts';
import { Queue } from './queue.ts';
import { FileStore } from './store.ts';
import { JOB_STATUSES, type JobStatus } from './types.ts';

const USAGE = `usage: jobq --data FILE [--now MS] <command>
  enqueue TYPE [JSON] [--delay MS] [--key KEY]
  list [--status STATUS] [--type TYPE]
  show ID
  stats
  dead
  requeue ID
  compact`;

export function main(argv: string[], out: (s: string) => void = console.log, err: (s: string) => void = console.error): number {
  let parsed;
  try {
    parsed = parseArgs({
      args: argv,
      allowPositionals: true,
      options: {
        data: { type: 'string' },
        now: { type: 'string' },
        delay: { type: 'string' },
        key: { type: 'string' },
        status: { type: 'string' },
        type: { type: 'string' },
        help: { type: 'boolean', short: 'h' },
      },
    });
  } catch (e) {
    err(`jobq: ${(e as Error).message}\n${USAGE}`);
    return 2;
  }
  const { values: o, positionals: [cmd, ...rest] } = parsed;
  if (o.help) {
    out(USAGE);
    return 0;
  }
  if (!o.data || !cmd) {
    err(USAGE);
    return 2;
  }
  const store = new FileStore(o.data);
  const clock = o.now !== undefined ? new ManualClock(Number(o.now)) : systemClock;
  const queue = new Queue(store, { clock });
  try {
    switch (cmd) {
      case 'enqueue': {
        const [type, json] = rest;
        if (!type) throw new UsageError('enqueue needs a job type');
        const job = queue.enqueue(type, json === undefined ? null : JSON.parse(json), {
          ...(o.delay !== undefined && { delayMs: Number(o.delay) }),
          ...(o.key !== undefined && { dedupeKey: o.key }),
        });
        out(job.id);
        return 0;
      }
      case 'list': {
        if (o.status !== undefined && !JOB_STATUSES.includes(o.status as JobStatus)) throw new UsageError(`unknown status ${o.status}`);
        out(jobTable(queue.list({ status: o.status as JobStatus | undefined, type: o.type })));
        return 0;
      }
      case 'show': {
        if (!rest[0]) throw new UsageError('show needs a job id');
        out(jobDetail(queue.get(rest[0])));
        return 0;
      }
      case 'stats':
        out(statsLine(queue.stats()));
        return 0;
      case 'dead':
        out(deadTable(queue.deadLetters()));
        return 0;
      case 'requeue': {
        if (!rest[0]) throw new UsageError('requeue needs a job id');
        out(queue.requeue(rest[0]).id);
        return 0;
      }
      case 'compact': {
        const garbage = store.garbage;
        store.compact();
        out(`dropped ${garbage} stale lines`);
        return 0;
      }
      default:
        throw new UsageError(`unknown command ${cmd}`);
    }
  } catch (e) {
    if (e instanceof UsageError) {
      err(`jobq: ${e.message}\n${USAGE}`);
      return 2;
    }
    if (e instanceof UnknownJobError || e instanceof JobStateError || e instanceof SyntaxError) {
      err(`jobq: ${e.message}`);
      return 1;
    }
    throw e;
  }
}

class UsageError extends Error {}

if (import.meta.main) process.exitCode = main(process.argv.slice(2));

```


## File src/clock.ts
```
export interface Clock {
  now(): number;
}

export const systemClock: Clock = { now: () => Date.now() };

/** A clock that only moves when told to; used by tests and by `jobq --now`. */
export class ManualClock implements Clock {
  #t: number;

  constructor(start = 0) {
    this.#t = start;
  }

  now(): number {
    return this.#t;
  }

  advance(ms: number): number {
    if (ms < 0) throw new RangeError('a manual clock only moves forward');
    this.#t += ms;
    return this.#t;
  }

  set(t: number): void {
    this.#t = t;
  }
}

```


## File src/errors.ts
```
export class UnknownJobError extends Error {
  readonly jobId: string;

  constructor(jobId: string) {
    super(`no job ${jobId}`);
    this.name = 'UnknownJobError';
    this.jobId = jobId;
  }
}

/** The job is not in a state that allows the operation (for example requeueing a job that is not dead). */
export class JobStateError extends Error {
  readonly jobId: string;

  constructor(jobId: string, message: string) {
    super(`${jobId}: ${message}`);
    this.name = 'JobStateError';
    this.jobId = jobId;
  }
}

/** A lease is no longer valid because it expired or the job was claimed again or finished. */
export class StaleLeaseError extends JobStateError {
  constructor(jobId: string, message = 'lease is stale') {
    super(jobId, message);
    this.name = 'StaleLeaseError';
  }
}

/** Thrown by a handler when retrying the job cannot succeed. */
export class PermanentError extends Error {
  constructor(message?: string, options?: ErrorOptions) {
    super(message, options);
    this.name = 'PermanentError';
  }
}

export function errorMessage(err: unknown): string {
  if (err instanceof Error) return err.message || err.name;
  if (typeof err === 'string') return err;
  try {
    return JSON.stringify(err) ?? String(err);
  } catch {
    return String(err);
  }
}

```


## File src/format.ts
```
import type { JobRecord, Stats } from './types.ts';

function iso(t: number | undefined): string {
  return t === undefined ? '-' : new Date(t).toISOString().replace('.000Z', 'Z');
}

function clip(text: string, width: number): string {
  return text.length <= width ? text : text.slice(0, width - 1) + '…';
}

function table(rows: string[][]): string {
  const widths = rows[0].map((_, c) => Math.max(...rows.map((r) => r[c].length)));
  return rows.map((r) => r.map((cell, c) => cell.padEnd(widths[c])).join('  ').trimEnd()).join('\n');
}

export function jobTable(jobs: readonly JobRecord[]): string {
  const rows = [['ID', 'TYPE', 'STATUS', 'RUN AT', 'NOTE']];
  for (const j of jobs) rows.push([j.id, j.type, j.status, iso(j.runAt), clip(j.error ?? '', 40)]);
  return table(rows);
}

export function deadTable(jobs: readonly JobRecord[]): string {
  const rows = [['ID', 'TYPE', 'ATTEMPTS', 'ERROR']];
  for (const j of jobs) rows.push([j.id, j.type, String(j.attempts), clip(j.error ?? '', 40)]);
  return table(rows);
}

export function statsLine(s: Stats): string {
  return Object.entries(s)
    .map(([k, v]) => `${k}=${v}`)
    .join(' ');
}

export function jobDetail(j: JobRecord): string {
  const lines = [
    `id:        ${j.id}`,
    `type:      ${j.type}`,
    `status:    ${j.status}`,
    `attempts:  ${j.attempts}/${j.maxAttempts}`,
    `enqueued:  ${iso(j.enqueuedAt)}`,
    `run at:    ${iso(j.runAt)}`,
  ];
  if (j.dedupeKey) lines.push(`key:       ${j.dedupeKey}`);
  if (j.lease) lines.push(`lease:     ${j.lease.workerId} until ${iso(j.lease.expiresAt)}`);
  if (j.finishedAt !== undefined) lines.push(`finished:  ${iso(j.finishedAt)}`);
  if (j.deadAt !== undefined) lines.push(`dead at:   ${iso(j.deadAt)}`);
  if (j.error) lines.push(`error:     ${j.error}`);
  lines.push(`payload:   ${JSON.stringify(j.payload)}`);
  return lines.join('\n');
}

```


## File src/ids.ts
```
import { randomUUID } from 'node:crypto';

export interface IdSource {
  next(prefix: string): string;
}

export const randomIds: IdSource = { next: (prefix) => `${prefix}_${randomUUID().replaceAll('-', '').slice(0, 16)}` };

/** job_0001, job_0002, ...: predictable ids for tests and fixtures. */
export function sequentialIds(): IdSource {
  const counters = new Map<string, number>();
  return {
    next(prefix) {
      const n = (counters.get(prefix) ?? 0) + 1;
      counters.set(prefix, n);
      return `${prefix}_${String(n).padStart(4, '0')}`;
    },
  };
}

```


## File src/index.ts
```
export { ManualClock, systemClock, type Clock } from './clock.ts';
export { JobStateError, PermanentError, StaleLeaseError, UnknownJobError } from './errors.ts';
export { randomIds, sequentialIds, type IdSource } from './ids.ts';
export { Queue, type QueueOptions } from './queue.ts';
export { FileStore, MemoryStore, type JobStore } from './store.ts';
export type { EnqueueOptions, JobRecord, JobStatus, Lease, ListFilter, RetryOptions, Stats } from './types.ts';
export { Worker, type Handler, type JobContext, type WorkerOptions } from './worker.ts';

```


## File src/queue.ts
```
import { systemClock, type Clock } from './clock.ts';
import { JobStateError, PermanentError, StaleLeaseError, UnknownJobError, errorMessage } from './errors.ts';
import { randomIds, type IdSource } from './ids.ts';
import type { JobStore } from './store.ts';
import { JOB_STATUSES, type EnqueueOptions, type JobRecord, type Lease, type ListFilter, type RetryOptions, type Stats } from './types.ts';

export interface QueueOptions {
  clock?: Clock;
  ids?: IdSource;
  /** How long a claim is valid. A worker that has not finished by then loses the job to the next claim. */
  leaseMs?: number;
  retry?: RetryOptions;
}

export class Queue {
  readonly store: JobStore;
  readonly clock: Clock;
  readonly leaseMs: number;
  readonly retry: Required<RetryOptions>;
  #ids: IdSource;

  constructor(store: JobStore, opts: QueueOptions = {}) {
    this.store = store;
    this.clock = opts.clock ?? systemClock;
    this.#ids = opts.ids ?? randomIds;
    this.leaseMs = opts.leaseMs ?? 30_000;
    if (!(this.leaseMs > 0)) throw new RangeError('leaseMs must be positive');
    this.retry = {
      maxAttempts: opts.retry?.maxAttempts ?? 3,
      baseDelayMs: opts.retry?.baseDelayMs ?? 1_000,
      maxDelayMs: opts.retry?.maxDelayMs ?? 60_000,
    };
    if (!Number.isInteger(this.retry.maxAttempts) || this.retry.maxAttempts < 1) {
      throw new RangeError('retry.maxAttempts must be a positive integer');
    }
    if (!Number.isFinite(this.retry.baseDelayMs) || this.retry.baseDelayMs < 0) {
      throw new RangeError('retry.baseDelayMs must be non-negative');
    }
    if (!Number.isFinite(this.retry.maxDelayMs) || this.retry.maxDelayMs < 0) {
      throw new RangeError('retry.maxDelayMs must be non-negative');
    }
  }

  enqueue(type: string, payload: unknown, opts: EnqueueOptions = {}): JobRecord {
    if (!type) throw new TypeError('job type must be a non-empty string');
    if (opts.runAt !== undefined && opts.delayMs !== undefined) throw new TypeError('give runAt or delayMs, not both');
    const maxAttempts = opts.maxAttempts ?? this.retry.maxAttempts;
    if (!Number.isInteger(maxAttempts) || maxAttempts < 1) throw new RangeError('maxAttempts must be a positive integer');
    const now = this.clock.now();
    if (opts.dedupeKey !== undefined) {
      const twin = this.store
        .all()
        .map((j) => this.#resolve(j, now))
        .find((j) => j.dedupeKey === opts.dedupeKey && (j.status === 'queued' || j.status === 'running'));
      if (twin) return twin;
    }
    const job: JobRecord = {
      id: this.#ids.next('job'),
      type,
      payload,
      status: 'queued',
      enqueuedAt: now,
      runAt: opts.runAt ?? now + (opts.delayMs ?? 0),
      attempts: 0,
      maxAttempts,
      ...(opts.dedupeKey !== undefined && { dedupeKey: opts.dedupeKey }),
    };
    this.store.put(job);
    return job;
  }

  /** The next runnable job of one of `types` (any type when omitted), oldest runAt first, or null. */
  claim(workerId: string, types?: readonly string[]): Lease | null {
    const now = this.clock.now();
    const ready = this.store
      .all()
      .map((j) => this.#resolve(j, now))
      .filter((j) => (!types || types.includes(j.type)) && j.status === 'queued' && j.runAt <= now)
      .sort((a, b) => a.runAt - b.runAt || a.enqueuedAt - b.enqueuedAt || a.id.localeCompare(b.id));
    const job = ready[0];
    if (!job) return null;
    const lease = { token: this.#ids.next('lease'), workerId, expiresAt: now + this.leaseMs };
    const claimed: JobRecord = { ...job, status: 'running', attempts: job.attempts + 1, lease, startedAt: now };
    this.store.put(claimed);
    return { jobId: job.id, ...lease, job: claimed };
  }

  complete(lease: Lease, result?: unknown): JobRecord {
    const job = this.#running(lease);
    const done: JobRecord = { ...job, status: 'done', finishedAt: this.clock.now(), result, lease: undefined, error: undefined, deadAt: undefined };
    this.store.put(done);
    return done;
  }

  fail(lease: Lease, error: unknown): JobRecord {
    const job = this.#running(lease);
    const next = this.#failTransition(job, this.clock.now(), error, error instanceof PermanentError);
    this.store.put(next);
    return next;
  }

  /** Push a running job's lease out, for handlers that know they need longer. */
  extend(lease: Lease, ms = this.leaseMs): Lease {
    if (!(ms > 0) || !Number.isFinite(ms)) throw new RangeError('lease extension must be positive');
    const job = this.#running(lease);
    const expiresAt = this.clock.now() + ms;
    const next = { ...job, lease: { ...job.lease!, expiresAt } };
    this.store.put(next);
    return { ...lease, expiresAt, job: next };
  }

  get(id: string): JobRecord {
    const job = this.store.get(id);
    if (!job) throw new UnknownJobError(id);
    return this.#resolve(job);
  }

  list(filter: ListFilter = {}): JobRecord[] {
    const now = this.clock.now();
    return this.store
      .all()
      .map((j) => this.#resolve(j, now))
      .filter((j) => (!filter.status || j.status === filter.status) && (!filter.type || j.type === filter.type))
      .sort((a, b) => a.enqueuedAt - b.enqueuedAt || a.id.localeCompare(b.id));
  }

  deadLetters(): JobRecord[] {
    const now = this.clock.now();
    return this.store
      .all()
      .map((j) => this.#resolve(j, now))
      .filter((j) => j.status === 'dead')
      .sort((a, b) => (a.deadAt ?? 0) - (b.deadAt ?? 0) || a.id.localeCompare(b.id));
  }

  requeue(id: string): JobRecord {
    const job = this.get(id);
    if (job.status !== 'dead') throw new JobStateError(id, `is ${job.status}, not dead`);
    const now = this.clock.now();
    const requeued: JobRecord = {
      ...job,
      status: 'queued',
      attempts: 0,
      runAt: now,
      error: undefined,
      deadAt: undefined,
      finishedAt: undefined,
      startedAt: undefined,
      lease: undefined,
    };
    this.store.put(requeued);
    return requeued;
  }

  stats(): Stats {
    const now = this.clock.now();
    const out = Object.fromEntries(JOB_STATUSES.map((s) => [s, 0])) as Stats;
    for (const j of this.store.all()) out[this.#resolve(j, now).status]++;
    return out;
  }

  #normalize(raw: JobRecord): JobRecord {
    const status = (raw.status as string) === 'failed' ? 'dead' : raw.status;
    return {
      ...raw,
      status,
      attempts: raw.attempts ?? (status === 'running' ? 1 : 0),
      maxAttempts: raw.maxAttempts ?? this.retry.maxAttempts,
      ...(status === 'dead' && raw.deadAt === undefined && raw.finishedAt !== undefined && { deadAt: raw.finishedAt }),
    };
  }

  #backoff(attempt: number): number {
    if (this.retry.baseDelayMs === 0) return 0;
    return Math.min(this.retry.maxDelayMs, this.retry.baseDelayMs * 2 ** (attempt - 1));
  }

  #failTransition(job: JobRecord, at: number, error: unknown, permanent = false): JobRecord {
    const msg = errorMessage(error);
    if (!permanent && job.attempts < job.maxAttempts) {
      return {
        ...job,
        status: 'queued',
        runAt: at + this.#backoff(job.attempts),
        error: msg,
        lease: undefined,
        finishedAt: undefined,
        deadAt: undefined,
      };
    }
    return {
      ...job,
      status: 'dead',
      deadAt: at,
      finishedAt: at,
      error: msg,
      lease: undefined,
    };
  }

  #resolve(raw: JobRecord, now = this.clock.now()): JobRecord {
    const job = this.#normalize(raw);
    if (job.status === 'running' && job.lease !== undefined && job.lease.expiresAt <= now) {
      return this.#failTransition(job, job.lease.expiresAt, 'lease expired');
    }
    return job;
  }

  #running(lease: Lease): JobRecord {
    const raw = this.store.get(lease.jobId);
    if (!raw) throw new UnknownJobError(lease.jobId);
    const job = this.#resolve(raw);
    if (job.status !== 'running' || !job.lease || job.lease.token !== lease.token) {
      throw new StaleLeaseError(job.id, `lease ${lease.token} is stale (job is ${job.status})`);
    }
    return job;
  }
}

```


## File src/store.ts
```
import { appendFileSync, existsSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import type { JobRecord } from './types.ts';

export interface JobStore {
  get(id: string): JobRecord | undefined;
  put(job: JobRecord): void;
  all(): JobRecord[];
}

/** Records are copied in and out so callers can never mutate stored state by accident. */
export class MemoryStore implements JobStore {
  #jobs = new Map<string, JobRecord>();

  get(id: string): JobRecord | undefined {
    const job = this.#jobs.get(id);
    return job && structuredClone(job);
  }

  put(job: JobRecord): void {
    this.#jobs.set(job.id, structuredClone(job));
  }

  all(): JobRecord[] {
    return [...this.#jobs.values()].map((j) => structuredClone(j));
  }
}

/**
 * Append-only JSON-lines log: every put() appends the whole record, the last line for an id wins.
 * A torn last line (the process died mid-write) is ignored on load. compact() rewrites the log
 * with one line per job.
 */
export class FileStore implements JobStore {
  readonly path: string;
  #mem = new MemoryStore();
  #lines = 0;

  constructor(path: string) {
    this.path = path;
    if (!existsSync(path)) return;
    const text = readFileSync(path, 'utf8');
    const lines = text.split('\n');
    lines.forEach((line, i) => {
      if (!line.trim()) return;
      let rec: unknown;
      try {
        rec = JSON.parse(line);
      } catch (err) {
        if (i === lines.length - 1) return; // torn write at the very end
        throw new Error(`${path}:${i + 1}: not valid JSON`, { cause: err });
      }
      this.#mem.put(parseRecord(rec, `${path}:${i + 1}`));
      this.#lines++;
    });
  }

  get(id: string): JobRecord | undefined {
    return this.#mem.get(id);
  }

  put(job: JobRecord): void {
    this.#mem.put(job);
    appendFileSync(this.path, JSON.stringify(job) + '\n');
    this.#lines++;
  }

  all(): JobRecord[] {
    return this.#mem.all();
  }

  /** Lines in the log that no longer describe the current state. */
  get garbage(): number {
    return this.#lines - this.#mem.all().length;
  }

  compact(): void {
    const tmp = `${this.path}.tmp`;
    const jobs = this.#mem.all();
    writeFileSync(tmp, jobs.map((j) => JSON.stringify(j) + '\n').join(''));
    renameSync(tmp, this.path);
    this.#lines = jobs.length;
  }
}

const STATUSES = new Set(['queued', 'running', 'done', 'dead', 'failed']);

function parseRecord(raw: unknown, where: string): JobRecord {
  if (typeof raw !== 'object' || raw === null) throw new Error(`${where}: record is not an object`);
  const r = { ...(raw as Record<string, unknown>) };
  for (const key of ['id', 'type'] as const) {
    if (typeof r[key] !== 'string' || !r[key]) throw new Error(`${where}: ${key} must be a non-empty string`);
  }
  if (typeof r.status !== 'string' || !STATUSES.has(r.status)) throw new Error(`${where}: unknown status ${String(r.status)}`);
  for (const key of ['enqueuedAt', 'runAt'] as const) {
    if (typeof r[key] !== 'number' || !Number.isFinite(r[key])) throw new Error(`${where}: ${key} must be a number`);
  }
  if (r.attempts === undefined) {
    r.attempts = r.status === 'running' ? 1 : 0;
  } else if (typeof r.attempts !== 'number' || !Number.isInteger(r.attempts) || r.attempts < 0) {
    throw new Error(`${where}: attempts must be a non-negative integer`);
  }
  if (r.maxAttempts !== undefined && (typeof r.maxAttempts !== 'number' || !Number.isInteger(r.maxAttempts) || r.maxAttempts < 1)) {
    throw new Error(`${where}: maxAttempts must be a positive integer`);
  }
  if (r.status === 'failed') {
    r.status = 'dead';
    if (r.deadAt === undefined && typeof r.finishedAt === 'number') r.deadAt = r.finishedAt;
  }
  return r as unknown as JobRecord;
}

```


## File src/types.ts
```
export type JobStatus = 'queued' | 'running' | 'done' | 'dead';

export const JOB_STATUSES: readonly JobStatus[] = ['queued', 'running', 'done', 'dead'];

export interface LeaseInfo {
  token: string;
  workerId: string;
  expiresAt: number;
}

export interface RetryOptions {
  maxAttempts?: number;
  baseDelayMs?: number;
  maxDelayMs?: number;
}

/** One job as it is stored. Times are epoch milliseconds from the queue's clock. */
export interface JobRecord {
  id: string;
  type: string;
  payload: unknown;
  status: JobStatus;
  enqueuedAt: number;
  /** The job may not be claimed before this time. */
  runAt: number;
  attempts: number;
  maxAttempts: number;
  dedupeKey?: string;
  lease?: LeaseInfo;
  startedAt?: number;
  finishedAt?: number;
  deadAt?: number;
  result?: unknown;
  error?: string;
}

/** Handed to the worker that claimed a job; pass it back to complete() or fail(). */
export interface Lease {
  jobId: string;
  token: string;
  workerId: string;
  expiresAt: number;
  job: JobRecord;
}

export interface EnqueueOptions {
  /** Absolute time before which the job is not claimed. */
  runAt?: number;
  /** Relative alternative to runAt. */
  delayMs?: number;
  /** While a job with this key is queued or running, enqueue returns that job instead of a new one. */
  dedupeKey?: string;
  /** Override the queue's maxAttempts for this job. */
  maxAttempts?: number;
}

export interface ListFilter {
  status?: JobStatus;
  type?: string;
}

export type Stats = Record<JobStatus, number>;

```


## File src/worker.ts
```
import type { Queue } from './queue.ts';
import type { JobRecord, Lease } from './types.ts';

export interface JobContext {
  jobId: string;
  attempt: number;
  lease: Lease;
  /** Ask for more time before the lease runs out. */
  extend(ms?: number): void;
}

export type Handler = (payload: unknown, ctx: JobContext) => unknown | Promise<unknown>;

export interface WorkerOptions {
  id?: string;
  /** Called after each job settles; the CLI uses it for progress lines. */
  onSettled?: (job: JobRecord) => void;
}

export class Worker {
  readonly id: string;
  readonly queue: Queue;
  #handlers: Map<string, Handler>;
  #onSettled?: (job: JobRecord) => void;

  constructor(queue: Queue, handlers: Record<string, Handler>, opts: WorkerOptions = {}) {
    this.queue = queue;
    this.id = opts.id ?? 'worker-1';
    this.#handlers = new Map(Object.entries(handlers));
    this.#onSettled = opts.onSettled;
    if (this.#handlers.size === 0) throw new TypeError('a worker needs at least one handler');
  }

  /** Claim and run one job. Returns the settled job, or null when nothing is runnable now. */
  async runOnce(): Promise<JobRecord | null> {
    let lease = this.queue.claim(this.id, [...this.#handlers.keys()]);
    if (!lease) return null;
    const handler = this.#handlers.get(lease.job.type)!;
    const ctx: JobContext = {
      jobId: lease.jobId,
      attempt: lease.job.attempts,
      lease,
      extend: (ms) => {
        lease = this.queue.extend(lease!, ms);
        ctx.lease = lease;
      },
    };
    let result: unknown;
    let failed = false;
    let handlerErr: unknown;
    try {
      result = await handler(lease.job.payload, ctx);
    } catch (err) {
      failed = true;
      handlerErr = err;
    }
    const settled = failed ? this.queue.fail(lease, handlerErr) : this.queue.complete(lease, result);
    this.#onSettled?.(settled);
    return settled;
  }

  /** Run jobs until none is runnable at the current time; returns how many ran. */
  async drain(limit = 10_000): Promise<number> {
    let n = 0;
    while (n < limit && (await this.runOnce())) n++;
    return n;
  }
}

```


## File tests/cli.test.ts
```
import assert from 'node:assert/strict';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { main } from '../src/cli.ts';
import { FileStore, ManualClock, PermanentError, Queue } from '../src/index.ts';

function cli(...args: string[]) {
  const out: string[] = [];
  const err: string[] = [];
  const code = main(args, (s) => out.push(s), (s) => err.push(s));
  return { code, out: out.join('\n'), err: err.join('\n') };
}

test('enqueue, list, show, stats', () => {
  const data = join(mkdtempSync(join(tmpdir(), 'jobq-cli-')), 'jobs.jsonl');
  const { code, out: id } = cli('--data', data, '--now', '1000', 'enqueue', 'invoice', '{"n":4}', '--key', 'inv-4');
  assert.equal(code, 0);
  assert.match(cli('--data', data, 'list').out, new RegExp(`${id}\\s+invoice\\s+queued`));
  assert.match(cli('--data', data, 'show', id).out, /payload:\s+\{"n":4\}/);
  assert.match(cli('--data', data, 'stats').out, /queued=1/);
  assert.equal(cli('--data', data, 'show', 'job_nope').code, 1);
  assert.equal(cli('--data', data, 'frobnicate').code, 2);
  assert.equal(cli('--data', data, 'list', '--status', 'failed').code, 2);
});

test('stats dead=, dead list, and requeue', () => {
  const data = join(mkdtempSync(join(tmpdir(), 'jobq-cli-')), 'jobs.jsonl');
  const clock = new ManualClock(1_000);
  const q = new Queue(new FileStore(data), { clock });
  const job = q.enqueue('invoice', { n: 7 });
  q.fail(q.claim('w1')!, new PermanentError('no customer'));

  const statsRes = cli('--data', data, '--now', '2000', 'stats');
  assert.equal(statsRes.code, 0);
  assert.match(statsRes.out, /dead=1/);
  assert.doesNotMatch(statsRes.out, /failed=/);

  const listDead = cli('--data', data, '--now', '2000', 'list', '--status', 'dead');
  assert.equal(listDead.code, 0);
  assert.match(listDead.out, new RegExp(`${job.id}\\s+invoice\\s+dead`));

  const deadRes = cli('--data', data, '--now', '2000', 'dead');
  assert.equal(deadRes.code, 0);
  assert.match(deadRes.out, new RegExp(`${job.id}\\s+invoice\\s+1\\s+no customer`));

  const reqRes = cli('--data', data, '--now', '2500', 'requeue', job.id);
  assert.equal(reqRes.code, 0);
  assert.equal(reqRes.out, job.id);

  assert.match(cli('--data', data, '--now', '2500', 'stats').out, /queued=1.*dead=0/);
  assert.equal(cli('--data', data, '--now', '2500', 'requeue', job.id).code, 1);
});

```


## File tests/queue.test.ts
```
import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  JobStateError,
  ManualClock,
  MemoryStore,
  PermanentError,
  Queue,
  StaleLeaseError,
  UnknownJobError,
  sequentialIds,
  type QueueOptions,
} from '../src/index.ts';

function setup(leaseMs = 5_000, retry?: QueueOptions['retry']) {
  const clock = new ManualClock(1_000_000);
  const store = new MemoryStore();
  const queue = new Queue(store, { clock, ids: sequentialIds(), leaseMs, retry });
  return { clock, store, queue };
}

test('claims in runAt order and skips jobs that are not due', () => {
  const { clock, queue } = setup(60_000);
  const later = queue.enqueue('resize', { w: 100 }, { delayMs: 10_000 });
  const first = queue.enqueue('resize', { w: 200 });
  const second = queue.enqueue('invoice', { n: 7 });
  assert.equal(queue.claim('w1')?.jobId, first.id);
  assert.equal(queue.claim('w1')?.jobId, second.id);
  assert.equal(queue.claim('w1'), null);
  clock.advance(10_000);
  assert.equal(queue.claim('w1')?.jobId, later.id);
});

test('claim filters by type', () => {
  const { queue } = setup();
  queue.enqueue('resize', {});
  const inv = queue.enqueue('invoice', {});
  assert.equal(queue.claim('w1', ['invoice'])?.jobId, inv.id);
  assert.equal(queue.claim('w1', ['invoice']), null);
});

test('complete stores the result and frees the lease', () => {
  const { queue } = setup();
  const job = queue.enqueue('invoice', { n: 1 });
  const lease = queue.claim('w1')!;
  const done = queue.complete(lease, { pdf: 'a.pdf' });
  assert.equal(done.status, 'done');
  assert.deepEqual(queue.get(job.id).result, { pdf: 'a.pdf' });
  assert.equal(queue.get(job.id).lease, undefined);
  assert.throws(() => queue.complete(lease, null), JobStateError);
});

test('dedupe key returns the waiting job', () => {
  const { queue } = setup();
  const a = queue.enqueue('invoice', { n: 1 }, { dedupeKey: 'inv-1' });
  const b = queue.enqueue('invoice', { n: 2 }, { dedupeKey: 'inv-1' });
  assert.equal(b.id, a.id);
  queue.complete(queue.claim('w1')!, null);
  assert.notEqual(queue.enqueue('invoice', { n: 3 }, { dedupeKey: 'inv-1' }).id, a.id);
});

test('a job whose worker vanished can be claimed again later', () => {
  const { clock, queue } = setup(5_000);
  const job = queue.enqueue('resize', {});
  assert.equal(queue.claim('w1')?.jobId, job.id);
  assert.equal(queue.claim('w2'), null);
  clock.advance(120_000);
  const again = queue.claim('w2');
  assert.equal(again?.jobId, job.id);
  assert.equal(again?.workerId, 'w2');
});

test('extend keeps the job away from other workers', () => {
  const { clock, queue } = setup(5_000);
  queue.enqueue('resize', {});
  const lease = queue.claim('w1')!;
  clock.advance(4_000);
  queue.extend(lease, 10_000);
  clock.advance(5_000);
  assert.equal(queue.claim('w2'), null);
});

test('list, stats and unknown ids', () => {
  const { queue } = setup();
  queue.enqueue('resize', {});
  queue.enqueue('invoice', {});
  queue.complete(queue.claim('w1')!, null);
  assert.deepEqual(queue.list({ status: 'queued' }).map((j) => j.type), ['invoice']);
  assert.equal(queue.stats().done, 1);
  assert.equal(queue.stats().queued, 1);
  assert.throws(() => queue.get('job_9999'), UnknownJobError);
});

test('runAt and delayMs together are refused', () => {
  const { queue } = setup();
  assert.throws(() => queue.enqueue('x', {}, { runAt: 5, delayMs: 5 }), TypeError);
});

test('retries with exponential backoff capped at maxDelayMs then moves to dead', () => {
  const { clock, queue } = setup(5_000, { maxAttempts: 4, baseDelayMs: 1_000, maxDelayMs: 3_500 });
  const job = queue.enqueue('invoice', { n: 1 });
  assert.equal(job.attempts, 0);
  assert.equal(job.maxAttempts, 4);

  // Attempt 1 fails -> delay 1000ms
  const l1 = queue.claim('w1')!;
  assert.equal(l1.job.attempts, 1);
  const f1 = queue.fail(l1, new Error('smtp 1'));
  assert.equal(f1.status, 'queued');
  assert.equal(f1.attempts, 1);
  assert.equal(f1.runAt, clock.now() + 1_000);
  assert.equal(f1.error, 'smtp 1');
  assert.equal(queue.claim('w1'), null);

  // Attempt 2 fails -> delay 2000ms
  clock.advance(1_000);
  const l2 = queue.claim('w1')!;
  assert.equal(l2.job.attempts, 2);
  const f2 = queue.fail(l2, new Error('smtp 2'));
  assert.equal(f2.status, 'queued');
  assert.equal(f2.runAt, clock.now() + 2_000);

  // Attempt 3 fails -> delay min(3500, 4000) = 3500ms
  clock.advance(2_000);
  const l3 = queue.claim('w1')!;
  assert.equal(l3.job.attempts, 3);
  const f3 = queue.fail(l3, new Error('smtp 3'));
  assert.equal(f3.status, 'queued');
  assert.equal(f3.runAt, clock.now() + 3_500);

  // Attempt 4 fails -> dead
  clock.advance(3_500);
  const l4 = queue.claim('w1')!;
  assert.equal(l4.job.attempts, 4);
  const f4 = queue.fail(l4, new Error('smtp 4'));
  assert.equal(f4.status, 'dead');
  assert.equal(f4.deadAt, clock.now());
  assert.equal(f4.error, 'smtp 4');
  assert.equal(queue.claim('w1'), null);
  assert.equal(queue.stats().dead, 1);
});

test('enqueue maxAttempts overrides queue default and stays fixed when default changes', () => {
  const { clock, store, queue } = setup(5_000, { maxAttempts: 3, baseDelayMs: 100 });
  const custom = queue.enqueue('invoice', { n: 1 }, { maxAttempts: 2 });
  const inherited = queue.enqueue('invoice', { n: 2 }, { delayMs: 1_000 });
  assert.equal(custom.maxAttempts, 2);
  assert.equal(inherited.maxAttempts, 3);

  const q2 = new Queue(store, { clock, retry: { maxAttempts: 10, baseDelayMs: 100 } });
  assert.equal(q2.get(custom.id).maxAttempts, 2);
  assert.equal(q2.get(inherited.id).maxAttempts, 3);

  q2.fail(q2.claim('w1')!, 'err1');
  clock.advance(100);
  const dead = q2.fail(q2.claim('w1')!, 'err2');
  assert.equal(dead.id, custom.id);
  assert.equal(dead.status, 'dead');
});

test('PermanentError kills job immediately without retry', () => {
  const { queue } = setup(5_000, { maxAttempts: 5 });
  const job = queue.enqueue('invoice', { id: 9 });
  const lease = queue.claim('w1')!;
  const settled = queue.fail(lease, new PermanentError('customer deleted'));
  assert.equal(settled.id, job.id);
  assert.equal(settled.status, 'dead');
  assert.equal(settled.attempts, 1);
  assert.equal(settled.error, 'customer deleted');
  assert.equal(queue.claim('w1'), null);
});

test('lost worker lease expiry counts as failed attempt from expiresAt and is seen by all read APIs', () => {
  const { clock, queue } = setup(5_000, { maxAttempts: 2, baseDelayMs: 1_000, maxDelayMs: 60_000 });
  const job = queue.enqueue('invoice', { n: 1 });
  const l1 = queue.claim('w1')!;
  const expiresAt1 = l1.expiresAt; // 1_005_000

  // Advance just past expiry, but before backoff (1_006_000)
  clock.advance(5_500); // 1_005_500
  const seen = queue.get(job.id);
  assert.equal(seen.status, 'queued');
  assert.equal(seen.attempts, 1);
  assert.equal(seen.error, 'lease expired');
  assert.equal(seen.runAt, expiresAt1 + 1_000);
  assert.equal(queue.list({ status: 'queued' }).length, 1);
  assert.equal(queue.list({ status: 'running' }).length, 0);
  assert.deepEqual(queue.stats(), { queued: 1, running: 0, done: 0, dead: 0 });
  assert.equal(queue.deadLetters().length, 0);
  assert.equal(queue.claim('w2'), null);

  // Advance past backoff and let second worker also vanish
  clock.advance(500); // 1_006_000
  const l2 = queue.claim('w2')!;
  assert.equal(l2.job.attempts, 2);
  const expiresAt2 = l2.expiresAt; // 1_011_000
  clock.advance(10_000); // 1_016_000

  const dead = queue.get(job.id);
  assert.equal(dead.status, 'dead');
  assert.equal(dead.deadAt, expiresAt2);
  assert.equal(dead.error, 'lease expired');
  assert.deepEqual(queue.stats(), { queued: 0, running: 0, done: 0, dead: 1 });
  assert.deepEqual(queue.list({ status: 'dead' }).map((j) => j.id), [job.id]);
  assert.deepEqual(queue.deadLetters().map((j) => j.id), [job.id]);
  assert.equal(queue.claim('w3'), null);
});

test('stale lease throws StaleLeaseError on complete, fail, and extend and changes nothing', () => {
  const { clock, queue } = setup(5_000, { maxAttempts: 3, baseDelayMs: 1_000 });
  const job = queue.enqueue('invoice', { n: 1 });
  const l1 = queue.claim('w1')!;

  // Expired lease before anyone else claims
  clock.advance(5_000);
  assert.throws(() => queue.complete(l1, 'late'), StaleLeaseError);
  assert.throws(() => queue.fail(l1, new Error('late')), StaleLeaseError);
  assert.throws(() => queue.extend(l1, 5_000), StaleLeaseError);
  assert.equal(queue.get(job.id).status, 'queued');
  assert.equal(queue.get(job.id).error, 'lease expired');

  // Reclaimed by w2; w1 cannot touch it, nor overwrite w2's completion
  clock.advance(1_000);
  const l2 = queue.claim('w2')!;
  assert.throws(() => queue.complete(l1, 'hijack'), StaleLeaseError);
  assert.throws(() => queue.fail(l1, new Error('hijack')), StaleLeaseError);
  assert.throws(() => queue.extend(l1, 5_000), StaleLeaseError);
  assert.equal(queue.get(job.id).lease?.workerId, 'w2');

  queue.complete(l2, { ok: true });
  assert.throws(() => queue.complete(l1, 'overwrite'), StaleLeaseError);
  assert.throws(() => queue.complete(l2, 'twice'), StaleLeaseError);
  assert.deepEqual(queue.get(job.id).result, { ok: true });
});

test('deadLetters ordering and requeue behavior', () => {
  const { clock, queue } = setup(5_000, { maxAttempts: 1 });
  const a = queue.enqueue('invoice', { n: 1 }, { dedupeKey: 'k1' });
  const b = queue.enqueue('invoice', { n: 2 });
  const c = queue.enqueue('invoice', { n: 3 });

  const la = queue.claim('w1')!;
  const lb = queue.claim('w1')!;
  const lc = queue.claim('w1')!;

  clock.advance(100);
  queue.fail(lb, new Error('b failed'));
  clock.advance(100);
  // a and c die at the exact same timestamp -> tie-broken by id
  queue.fail(lc, new Error('c failed'));
  queue.fail(la, new Error('a failed'));

  assert.deepEqual(queue.deadLetters().map((j) => j.id), [b.id, a.id, c.id]);

  // dedupeKey allows a new job once the old one is dead
  const replacement = queue.enqueue('invoice', { n: 99 }, { dedupeKey: 'k1' });
  assert.notEqual(replacement.id, a.id);

  // Requeueing non-dead or unknown throws
  assert.throws(() => queue.requeue(replacement.id), JobStateError);
  assert.throws(() => queue.requeue('job_missing'), UnknownJobError);

  // Requeueing dead job resets attempts, error, deadAt, and makes it due now
  clock.advance(50);
  const req = queue.requeue(a.id);
  assert.equal(req.status, 'queued');
  assert.equal(req.attempts, 0);
  assert.equal(req.runAt, clock.now());
  assert.equal(req.error, undefined);
  assert.equal(req.deadAt, undefined);
  assert.deepEqual(queue.deadLetters().map((j) => j.id), [b.id, c.id]);

  // Claiming replacement first (earlier runAt) or requeued a
  const claimed1 = queue.claim('w1')!;
  const claimed2 = queue.claim('w1')!;
  const ids = [claimed1.jobId, claimed2.jobId].sort();
  assert.deepEqual(ids, [a.id, replacement.id].sort());
});

test('validation rejects invalid retry options', () => {
  const { queue } = setup();
  assert.throws(() => new Queue(new MemoryStore(), { retry: { maxAttempts: 0 } }), RangeError);
  assert.throws(() => new Queue(new MemoryStore(), { retry: { baseDelayMs: -1 } }), RangeError);
  assert.throws(() => new Queue(new MemoryStore(), { retry: { maxDelayMs: -5 } }), RangeError);
  assert.throws(() => queue.enqueue('x', {}, { maxAttempts: 0 }), RangeError);
});

```


## File tests/store.test.ts
```
import assert from 'node:assert/strict';
import { appendFileSync, mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { FileStore, ManualClock, Queue, sequentialIds } from '../src/index.ts';

const tmp = () => join(mkdtempSync(join(tmpdir(), 'jobq-')), 'jobs.jsonl');

test('state survives a restart', () => {
  const path = tmp();
  const clock = new ManualClock(50_000);
  const q1 = new Queue(new FileStore(path), { clock, ids: sequentialIds() });
  const a = q1.enqueue('invoice', { n: 1 });
  q1.enqueue('invoice', { n: 2 }, { delayMs: 1_000 });
  q1.complete(q1.claim('w1')!, { ok: true });
  const q2 = new Queue(new FileStore(path), { clock });
  assert.equal(q2.get(a.id).status, 'done');
  assert.deepEqual(q2.list({ status: 'queued' }).map((j) => j.payload), [{ n: 2 }]);
});

test('a torn last line is ignored', () => {
  const path = tmp();
  const q = new Queue(new FileStore(path), { clock: new ManualClock(1), ids: sequentialIds() });
  q.enqueue('invoice', {});
  appendFileSync(path, '{"id":"job_0002","type":"inv');
  assert.equal(new FileStore(path).all().length, 1);
});

test('compact keeps one line per job', () => {
  const path = tmp();
  const store = new FileStore(path);
  const q = new Queue(store, { clock: new ManualClock(1), ids: sequentialIds() });
  q.enqueue('a', {});
  q.complete(q.claim('w')!, null);
  assert.equal(store.garbage, 2);
  store.compact();
  assert.equal(readFileSync(path, 'utf8').trim().split('\n').length, 1);
  assert.equal(new FileStore(path).all()[0].status, 'done');
});

test('a broken line in the middle is an error', () => {
  const path = tmp();
  appendFileSync(path, 'nope\n{"id":"job_1","type":"a","status":"queued","enqueuedAt":1,"runAt":1}\n');
  assert.throws(() => new FileStore(path), /jobs.jsonl:1/);
});

test('loads legacy v0.4.0 log records with missing attempts, maxAttempts, and failed status', () => {
  const path = tmp();
  appendFileSync(
    path,
    [
      JSON.stringify({ id: 'job_0001', type: 'invoice', payload: { n: 1 }, status: 'queued', enqueuedAt: 100, runAt: 100 }),
      JSON.stringify({
        id: 'job_0002',
        type: 'invoice',
        payload: { n: 2 },
        status: 'running',
        enqueuedAt: 100,
        runAt: 100,
        lease: { token: 'lease_1', workerId: 'w1', expiresAt: 500 },
        startedAt: 100,
      }),
      JSON.stringify({
        id: 'job_0003',
        type: 'invoice',
        payload: { n: 3 },
        status: 'failed',
        enqueuedAt: 100,
        runAt: 100,
        finishedAt: 450,
        error: 'old failure',
      }),
    ].join('\n') + '\n',
  );

  const clock = new ManualClock(600);
  const queue = new Queue(new FileStore(path), { clock, retry: { maxAttempts: 5, baseDelayMs: 200 } });

  const queued = queue.get('job_0001');
  assert.equal(queued.attempts, 0);
  assert.equal(queued.maxAttempts, 5);

  // running record without attempts counts as 1 attempt, expired at 500 -> queued with runAt 700
  const expired = queue.get('job_0002');
  assert.equal(expired.status, 'queued');
  assert.equal(expired.attempts, 1);
  assert.equal(expired.maxAttempts, 5);
  assert.equal(expired.runAt, 700);
  assert.equal(expired.error, 'lease expired');

  // failed record loads as dead with deadAt = finishedAt
  const dead = queue.get('job_0003');
  assert.equal(dead.status, 'dead');
  assert.equal(dead.attempts, 0);
  assert.equal(dead.maxAttempts, 5);
  assert.equal(dead.deadAt, 450);
  assert.equal(dead.error, 'old failure');
  assert.deepEqual(queue.deadLetters().map((j) => j.id), ['job_0003']);
});

```


## File tests/worker.test.ts
```
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ManualClock, MemoryStore, PermanentError, Queue, StaleLeaseError, Worker, sequentialIds } from '../src/index.ts';

test('drain runs every due job with its handler', async () => {
  const clock = new ManualClock(0);
  const queue = new Queue(new MemoryStore(), { clock, ids: sequentialIds() });
  const seen: unknown[] = [];
  const worker = new Worker(queue, {
    resize: async (p) => {
      seen.push(p);
      return { ok: true };
    },
  });
  queue.enqueue('resize', { w: 1 });
  queue.enqueue('resize', { w: 2 });
  queue.enqueue('resize', { w: 3 }, { delayMs: 500 });
  queue.enqueue('invoice', { n: 1 });
  assert.equal(await worker.drain(), 2);
  assert.deepEqual(seen, [{ w: 1 }, { w: 2 }]);
  clock.advance(500);
  assert.equal(await worker.drain(), 1);
  assert.equal(queue.list({ type: 'invoice' })[0].status, 'queued');
});

test('a handler can extend its lease', async () => {
  const clock = new ManualClock(0);
  const queue = new Queue(new MemoryStore(), { clock, ids: sequentialIds(), leaseMs: 1_000 });
  const worker = new Worker(queue, {
    slow: (_p, ctx) => {
      clock.advance(900);
      ctx.extend(5_000);
      clock.advance(2_000);
      return 'ok';
    },
  });
  const job = queue.enqueue('slow', null);
  await worker.runOnce();
  assert.equal(queue.get(job.id).status, 'done');
});

test('passes 1-based attempt in JobContext and retries transient errors until done', async () => {
  const clock = new ManualClock(0);
  const queue = new Queue(new MemoryStore(), { clock, ids: sequentialIds(), retry: { maxAttempts: 3, baseDelayMs: 1_000 } });
  const seenAttempts: number[] = [];
  const worker = new Worker(queue, {
    invoice: (_p, ctx) => {
      seenAttempts.push(ctx.attempt);
      if (ctx.attempt < 3) throw new Error('mail server hiccup');
      return { sentOn: ctx.attempt };
    },
  });

  const job = queue.enqueue('invoice', { id: 1 });
  const first = await worker.runOnce();
  assert.equal(first?.status, 'queued');
  assert.equal(first?.error, 'mail server hiccup');

  clock.advance(1_000);
  const second = await worker.runOnce();
  assert.equal(second?.status, 'queued');

  clock.advance(2_000);
  const third = await worker.runOnce();
  assert.equal(third?.status, 'done');
  assert.equal(third?.error, undefined);
  assert.deepEqual(third?.result, { sentOn: 3 });
  assert.deepEqual(seenAttempts, [1, 2, 3]);
  assert.equal(queue.get(job.id).attempts, 3);
});

test('PermanentError in handler sends job directly to dead', async () => {
  const clock = new ManualClock(0);
  const queue = new Queue(new MemoryStore(), { clock, ids: sequentialIds(), retry: { maxAttempts: 5 } });
  const worker = new Worker(queue, {
    invoice: () => {
      throw new PermanentError('deleted customer');
    },
  });

  const job = queue.enqueue('invoice', { id: 2 });
  const settled = await worker.runOnce();
  assert.equal(settled?.status, 'dead');
  assert.equal(settled?.attempts, 1);
  assert.equal(settled?.error, 'deleted customer');
  assert.equal(queue.deadLetters().length, 1);
  assert.equal(queue.get(job.id).deadAt, 0);
});

test('slow worker rejects with StaleLeaseError and does not overwrite takeover outcome', async () => {
  const clock = new ManualClock(0);
  const queue = new Queue(new MemoryStore(), {
    clock,
    ids: sequentialIds(),
    leaseMs: 1_000,
    retry: { maxAttempts: 3, baseDelayMs: 500 },
  });
  const job = queue.enqueue('invoice', { id: 3 });

  const slowWorker = new Worker(
    queue,
    {
      invoice: () => {
        clock.advance(1_500); // lease expired at 1000, retry due at 1500
        const takeover = queue.claim('w2')!;
        queue.complete(takeover, 'from-w2');
        return 'from-w1';
      },
    },
    { id: 'w1' },
  );

  await assert.rejects(() => slowWorker.runOnce(), StaleLeaseError);
  assert.equal(queue.get(job.id).status, 'done');
  assert.equal(queue.get(job.id).result, 'from-w2');
});

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 1.0, "metrics": {"visible": {"ran": 27, "failed": 0, "ok": true, "failing": []}, "hidden": {"ran": 14, "failed": 0, "ok": true, "failing": []}, "original_tests_kept": true}}, "commands_run": 6, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```