# Submission L-FEATURE-TS-B

## Reply to the user

Implemented retries, lease-expiry reconciliation, stale-lease protection, dead-letter handling, legacy log compatibility, and CLI support as specified in [README.md](file://<project>/README.md).

### Changes
- **Types, errors, and exports** ([types.ts](file://<project>/src/types.ts), [errors.ts](file://<project>/src/errors.ts), [index.ts](file://<project>/src/index.ts)):
  - Replaced `'failed'` with `'dead'` in `JobStatus` / `JOB_STATUSES`.
  - Added `RetryOptions`, `EnqueueOptions.maxAttempts`, and `JobRecord` fields `attempts`, `maxAttempts`, and `deadAt`.
  - Added `StaleLeaseError` (subclass of `JobStateError`) and `PermanentError`, both exported from [index.ts](file://<project>/src/index.ts).
- **Queue retry, lease, and dead-letter mechanics** ([queue.ts](file://<project>/src/queue.ts)):
  - Added `QueueOptions.retry` (`{ maxAttempts: 3, baseDelayMs: 1_000, maxDelayMs: 60_000 }` defaults) and per-job `maxAttempts` storage at `enqueue` time.
  - `claim` increments `attempts`; `fail` retries with exponential backoff `min(maxDelayMs, baseDelayMs * 2 ** (n - 1))` while `n < maxAttempts` and error is not `PermanentError`, otherwise moves to `dead` with `deadAt = now`.
  - Expired leases (`lease.expiresAt <= now`) are reconciled into a failed attempt at `lease.expiresAt` with `'lease expired'` on `get`, `list`, `stats`, `deadLetters`, `claim`, `requeue`, and `enqueue` (`dedupeKey` checks).
  - `complete`, `fail`, and `extend` validate the lease token, `'running'` status, and expiry before mutating state, throwing `StaleLeaseError` without writing on stale/expired/taken-over/finished leases.
  - Added `deadLetters()` (ordered by `deadAt` then `id`) and `requeue(id)` (`queued`, `attempts: 0`, `runAt: now`, cleared `error`/`deadAt`).
- **Worker** ([worker.ts](file://<project>/src/worker.ts)):
  - Added 1-based `attempt` to `JobContext` and routed handler errors to `fail` while keeping `complete` outside the handler `try/catch`.
- **Legacy logs, formatting, and CLI** ([store.ts](file://<project>/src/store.ts), [format.ts](file://<project>/src/format.ts), [cli.ts](file://<project>/src/cli.ts)):
  - `FileStore` loads old `failed` records as `dead` with `deadAt = finishedAt` and defaults missing `attempts` to `1` for `running` and `0` otherwise; `Queue` supplies `retry.maxAttempts` for records missing `maxAttempts`.
  - Added `deadTable` and updated `jobDetail` in [format.ts](file://<project>/src/format.ts); added `dead` and `requeue ID` commands (and `JobStateError` handling) in [cli.ts](file://<project>/src/cli.ts).
- **Tests** ([queue.test.ts](file://<project>/tests/queue.test.ts), [store.test.ts](file://<project>/tests/store.test.ts), [worker.test.ts](file://<project>/tests/worker.test.ts), [cli.test.ts](file://<project>/tests/cli.test.ts)):
  - Added 10 new tests covering backoff/capping, `maxAttempts` persistence, `PermanentError`, expired lease reconciliation across readers and `dedupeKey`, `StaleLeaseError` on expired/taken-over/finished leases, `deadLetters`/`requeue`, `FileStore` legacy logs, `Worker` `ctx.attempt` and slow takeover, and CLI `stats`/`dead`/`requeue`.

### Design Decisions
- **Stale-lease checks do not reconcile before throwing**: `complete`, `fail`, and `extend` check `#validLease` without persisting an expiry transition so a stale call strictly changes nothing in the store, while subsequent `get`/`list`/`stats`/`deadLetters`/`claim` calls still reconcile and persist the expired transition once.
- **Separate `try/catch` for handler vs `complete` in `Worker.runOnce`**: Only handler exceptions are passed to `queue.fail`; a `StaleLeaseError` thrown by `queue.complete` propagates directly instead of being caught and passed back into `queue.fail`.
- **Clearing optional fields with property deletion (`omitFields`)**: Rather than leaving `{ lease: undefined, error: undefined }`, cleared properties are deleted so `MemoryStore` (`structuredClone`) and `FileStore` (JSON serialization) produce identical object shapes.
- **Two-stage legacy normalization**: `FileStore` converts `failed` -> `dead` and missing `attempts` on load, while `Queue` fills missing `maxAttempts` from `this.retry.maxAttempts` because `FileStore` is constructed independently of `Queue` retry defaults.

### Verification
- `node src/cli.ts --help`: exited 0.
- `node --test tests/*.test.ts`: 25/25 passed (0 failed, 0 skipped).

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

/** The job is not in a state that allows the operation (for example completing a job that is not running). */
export class JobStateError extends Error {
  readonly jobId: string;

  constructor(jobId: string, message: string) {
    super(`${jobId}: ${message}`);
    this.name = 'JobStateError';
    this.jobId = jobId;
  }
}

/** A worker tried to complete, fail, or extend using a lease that expired, was taken over, or already finished. */
export class StaleLeaseError extends JobStateError {
  constructor(jobId: string, message = 'lease is stale') {
    super(jobId, message);
    this.name = 'StaleLeaseError';
  }
}

/** An error indicating retrying the job cannot help; fail() moves the job straight to dead. */
export class PermanentError extends Error {
  constructor(message: string, options?: ErrorOptions) {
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

function renderTable(rows: string[][]): string {
  const widths = rows[0].map((_, c) => Math.max(...rows.map((r) => r[c].length)));
  return rows.map((r) => r.map((cell, c) => cell.padEnd(widths[c])).join('  ').trimEnd()).join('\n');
}

export function jobTable(jobs: readonly JobRecord[]): string {
  const rows = [['ID', 'TYPE', 'STATUS', 'RUN AT', 'NOTE']];
  for (const j of jobs) rows.push([j.id, j.type, j.status, iso(j.runAt), clip(j.error ?? '', 40)]);
  return renderTable(rows);
}

export function deadTable(jobs: readonly JobRecord[]): string {
  const rows = [['ID', 'TYPE', 'ATTEMPTS', 'ERROR']];
  for (const j of jobs) rows.push([j.id, j.type, String(j.attempts), clip(j.error ?? '', 40)]);
  return renderTable(rows);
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
import {
  JOB_STATUSES,
  type EnqueueOptions,
  type JobRecord,
  type Lease,
  type ListFilter,
  type RetryOptions,
  type Stats,
} from './types.ts';

export interface QueueOptions {
  clock?: Clock;
  ids?: IdSource;
  /** How long a claim is valid. A worker that has not finished by then loses the job to the next claim. */
  leaseMs?: number;
  retry?: RetryOptions;
}

const DEFAULT_RETRY: Required<RetryOptions> = {
  maxAttempts: 3,
  baseDelayMs: 1_000,
  maxDelayMs: 60_000,
};

function omitFields<T extends object>(obj: T, keys: readonly (keyof T)[]): T {
  const copy = { ...obj };
  for (const key of keys) delete copy[key];
  return copy;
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
    if (!(this.leaseMs > 0) || !Number.isFinite(this.leaseMs)) throw new RangeError('leaseMs must be positive');
    this.retry = {
      maxAttempts: opts.retry?.maxAttempts ?? DEFAULT_RETRY.maxAttempts,
      baseDelayMs: opts.retry?.baseDelayMs ?? DEFAULT_RETRY.baseDelayMs,
      maxDelayMs: opts.retry?.maxDelayMs ?? DEFAULT_RETRY.maxDelayMs,
    };
    if (!Number.isInteger(this.retry.maxAttempts) || this.retry.maxAttempts < 1) {
      throw new RangeError('maxAttempts must be a positive integer');
    }
    if (!Number.isFinite(this.retry.baseDelayMs) || this.retry.baseDelayMs < 0) {
      throw new RangeError('baseDelayMs must be non-negative');
    }
    if (!Number.isFinite(this.retry.maxDelayMs) || this.retry.maxDelayMs < 0) {
      throw new RangeError('maxDelayMs must be non-negative');
    }
  }

  enqueue(type: string, payload: unknown, opts: EnqueueOptions = {}): JobRecord {
    if (!type) throw new TypeError('job type must be a non-empty string');
    if (opts.runAt !== undefined && opts.delayMs !== undefined) throw new TypeError('give runAt or delayMs, not both');
    const maxAttempts = opts.maxAttempts ?? this.retry.maxAttempts;
    if (!Number.isInteger(maxAttempts) || maxAttempts < 1) {
      throw new RangeError('maxAttempts must be a positive integer');
    }
    const now = this.clock.now();
    if (opts.dedupeKey !== undefined) {
      const twin = this.#allReconciled(now).find(
        (j) => j.dedupeKey === opts.dedupeKey && (j.status === 'queued' || j.status === 'running'),
      );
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
    const ready = this.#allReconciled(now)
      .filter((j) => !types || types.includes(j.type))
      .filter((j) => j.status === 'queued' && j.runAt <= now)
      .sort((a, b) => a.runAt - b.runAt || a.enqueuedAt - b.enqueuedAt || a.id.localeCompare(b.id));
    const job = ready[0];
    if (!job) return null;
    const lease = { token: this.#ids.next('lease'), workerId, expiresAt: now + this.leaseMs };
    const claimed: JobRecord = {
      ...job,
      status: 'running',
      attempts: job.attempts + 1,
      lease,
      startedAt: now,
    };
    this.store.put(claimed);
    return { jobId: job.id, ...lease, job: claimed };
  }

  complete(lease: Lease, result?: unknown): JobRecord {
    const now = this.clock.now();
    const job = this.#validLease(lease, now);
    const done: JobRecord = { ...omitFields(job, ['lease', 'error']), status: 'done', finishedAt: now, result };
    this.store.put(done);
    return done;
  }

  fail(lease: Lease, error: unknown): JobRecord {
    const now = this.clock.now();
    const job = this.#validLease(lease, now);
    const next = this.#applyFailure(job, now, errorMessage(error), error instanceof PermanentError);
    this.store.put(next);
    return next;
  }

  /** Push a running job's lease out, for handlers that know they need longer. */
  extend(lease: Lease, ms = this.leaseMs): Lease {
    if (!(ms > 0) || !Number.isFinite(ms)) throw new RangeError('leaseMs must be positive');
    const now = this.clock.now();
    const job = this.#validLease(lease, now);
    const expiresAt = now + ms;
    const next = { ...job, lease: { ...job.lease!, expiresAt } };
    this.store.put(next);
    return { ...lease, expiresAt, job: next };
  }

  get(id: string): JobRecord {
    const job = this.store.get(id);
    if (!job) throw new UnknownJobError(id);
    return this.#reconcileJob(job, this.clock.now());
  }

  list(filter: ListFilter = {}): JobRecord[] {
    return this.#allReconciled(this.clock.now())
      .filter((j) => (!filter.status || j.status === filter.status) && (!filter.type || j.type === filter.type))
      .sort((a, b) => a.enqueuedAt - b.enqueuedAt || a.id.localeCompare(b.id));
  }

  stats(): Stats {
    const out = Object.fromEntries(JOB_STATUSES.map((s) => [s, 0])) as Stats;
    for (const j of this.#allReconciled(this.clock.now())) out[j.status]++;
    return out;
  }

  deadLetters(): JobRecord[] {
    return this.#allReconciled(this.clock.now())
      .filter((j) => j.status === 'dead')
      .sort((a, b) => (a.deadAt ?? 0) - (b.deadAt ?? 0) || a.id.localeCompare(b.id));
  }

  requeue(id: string): JobRecord {
    const now = this.clock.now();
    const job = this.#reconcileJob(this.#rawGet(id), now);
    if (job.status !== 'dead') throw new JobStateError(job.id, `is ${job.status}, not dead`);
    const requeued: JobRecord = {
      ...omitFields(job, ['lease', 'error', 'deadAt', 'finishedAt', 'startedAt', 'result']),
      status: 'queued',
      attempts: 0,
      runAt: now,
    };
    this.store.put(requeued);
    return requeued;
  }

  #rawGet(id: string): JobRecord {
    const job = this.store.get(id);
    if (!job) throw new UnknownJobError(id);
    return job;
  }

  #validLease(lease: Lease, now: number): JobRecord {
    const job = this.#normalize(this.#rawGet(lease.jobId));
    if (job.status !== 'running' || !job.lease || job.lease.token !== lease.token || job.lease.expiresAt <= now) {
      throw new StaleLeaseError(job.id);
    }
    return job;
  }

  #allReconciled(now: number): JobRecord[] {
    return this.store.all().map((j) => this.#reconcileJob(j, now));
  }

  #normalize(raw: JobRecord): JobRecord {
    const legacyStatus = (raw.status as string) === 'failed' ? 'dead' : raw.status;
    const attempts = raw.attempts ?? (legacyStatus === 'running' ? 1 : 0);
    const maxAttempts = raw.maxAttempts ?? this.retry.maxAttempts;
    if ((raw.status as string) === 'failed') {
      return {
        ...omitFields(raw, ['finishedAt']),
        status: 'dead',
        attempts,
        maxAttempts,
        deadAt: raw.deadAt ?? raw.finishedAt ?? raw.enqueuedAt,
      };
    }
    if (raw.attempts === attempts && raw.maxAttempts === maxAttempts) return raw;
    return { ...raw, attempts, maxAttempts };
  }

  #reconcileJob(raw: JobRecord, now: number): JobRecord {
    const job = this.#normalize(raw);
    if (job.status === 'running' && job.lease !== undefined && job.lease.expiresAt <= now) {
      const next = this.#applyFailure(job, job.lease.expiresAt, 'lease expired', false);
      this.store.put(next);
      return next;
    }
    return job;
  }

  #backoffMs(attempt: number): number {
    if (this.retry.baseDelayMs === 0) return 0;
    return Math.min(this.retry.maxDelayMs, this.retry.baseDelayMs * 2 ** Math.max(0, attempt - 1));
  }

  #applyFailure(job: JobRecord, failedAt: number, error: string, permanent: boolean): JobRecord {
    if (!permanent && job.attempts < job.maxAttempts) {
      return {
        ...omitFields(job, ['lease', 'deadAt', 'finishedAt']),
        status: 'queued',
        runAt: failedAt + this.#backoffMs(job.attempts),
        error,
      };
    }
    return {
      ...omitFields(job, ['lease', 'finishedAt']),
      status: 'dead',
      deadAt: failedAt,
      error,
    };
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
  if (r.attempts !== undefined && (typeof r.attempts !== 'number' || !Number.isInteger(r.attempts) || r.attempts < 0)) {
    throw new Error(`${where}: attempts must be a non-negative integer`);
  }
  if (r.maxAttempts !== undefined && (typeof r.maxAttempts !== 'number' || !Number.isInteger(r.maxAttempts) || r.maxAttempts < 1)) {
    throw new Error(`${where}: maxAttempts must be a positive integer`);
  }
  if (r.attempts === undefined) {
    r.attempts = r.status === 'running' ? 1 : 0;
  }
  if (r.status === 'failed') {
    r.status = 'dead';
    if (typeof r.deadAt !== 'number') {
      r.deadAt = typeof r.finishedAt === 'number' && Number.isFinite(r.finishedAt) ? r.finishedAt : r.enqueuedAt;
    }
    delete r.finishedAt;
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
  /** Override the queue's default maxAttempts for this job. */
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
    let settled: JobRecord;
    let result: unknown;
    try {
      result = await handler(lease.job.payload, ctx);
    } catch (err) {
      settled = this.queue.fail(lease, err);
      this.#onSettled?.(settled);
      return settled;
    }
    settled = this.queue.complete(lease, result);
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
  const stats = cli('--data', data, 'stats').out;
  assert.match(stats, /queued=1/);
  assert.match(stats, /dead=0/);
  assert.doesNotMatch(stats, /failed=/);
  assert.equal(cli('--data', data, 'show', 'job_nope').code, 1);
  assert.equal(cli('--data', data, 'frobnicate').code, 2);
});

test('dead and requeue commands', () => {
  const data = join(mkdtempSync(join(tmpdir(), 'jobq-cli-')), 'jobs.jsonl');
  const clock = new ManualClock(1_000);
  const q = new Queue(new FileStore(data), { clock });
  const job = q.enqueue('invoice', { n: 9 });
  const lease = q.claim('w1')!;
  q.fail(lease, new PermanentError('bad address'));

  const deadRes = cli('--data', data, '--now', '2000', 'dead');
  assert.equal(deadRes.code, 0);
  assert.match(deadRes.out, new RegExp(`${job.id}\\s+invoice\\s+1\\s+bad address`));
  assert.match(cli('--data', data, '--now', '2000', 'stats').out, /dead=1/);

  const reqRes = cli('--data', data, '--now', '2000', 'requeue', job.id);
  assert.equal(reqRes.code, 0);
  assert.equal(reqRes.out, job.id);
  assert.match(cli('--data', data, '--now', '2000', 'stats').out, /queued=1.*dead=0/);

  assert.equal(cli('--data', data, '--now', '2000', 'requeue', job.id).code, 1);
  assert.equal(cli('--data', data, '--now', '2000', 'requeue', 'job_missing').code, 1);
  assert.equal(cli('--data', data, 'requeue').code, 2);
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
} from '../src/index.ts';

function setup(leaseMs = 5_000, retry?: { maxAttempts?: number; baseDelayMs?: number; maxDelayMs?: number }) {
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

test('retries with exponential backoff capped by maxDelayMs then moves to dead', () => {
  const { clock, queue } = setup(5_000, { maxAttempts: 4, baseDelayMs: 1_000, maxDelayMs: 2_500 });
  const job = queue.enqueue('invoice', { n: 1 });
  assert.equal(job.attempts, 0);
  assert.equal(job.maxAttempts, 4);

  const l1 = queue.claim('w1')!;
  assert.equal(l1.job.attempts, 1);
  const f1 = queue.fail(l1, new Error('smtp 1'));
  assert.equal(f1.status, 'queued');
  assert.equal(f1.runAt, 1_001_000);
  assert.equal(f1.error, 'smtp 1');

  assert.equal(queue.claim('w1'), null);
  clock.advance(1_000);
  const l2 = queue.claim('w1')!;
  assert.equal(l2.job.attempts, 2);
  const f2 = queue.fail(l2, new Error('smtp 2'));
  assert.equal(f2.status, 'queued');
  assert.equal(f2.runAt, 1_003_000);

  clock.advance(2_000);
  const l3 = queue.claim('w1')!;
  assert.equal(l3.job.attempts, 3);
  const f3 = queue.fail(l3, new Error('smtp 3'));
  assert.equal(f3.status, 'queued');
  assert.equal(f3.runAt, 1_005_500);

  clock.advance(2_500);
  const l4 = queue.claim('w1')!;
  assert.equal(l4.job.attempts, 4);
  const dead = queue.fail(l4, new Error('smtp 4'));
  assert.equal(dead.status, 'dead');
  assert.equal(dead.deadAt, 1_005_500);
  assert.equal(dead.error, 'smtp 4');
  assert.equal(dead.lease, undefined);
  assert.equal(queue.stats().dead, 1);
});

test('enqueue maxAttempts override is stored with the job', () => {
  const clock = new ManualClock(1_000_000);
  const store = new MemoryStore();
  const q1 = new Queue(store, { clock, ids: sequentialIds(), retry: { maxAttempts: 3, baseDelayMs: 100 } });
  const custom = q1.enqueue('invoice', {}, { maxAttempts: 1 });
  const defaulted = q1.enqueue('invoice', {});
  assert.equal(custom.maxAttempts, 1);
  assert.equal(defaulted.maxAttempts, 3);

  const q2 = new Queue(store, { clock, retry: { maxAttempts: 5, baseDelayMs: 100 } });
  assert.equal(q2.get(custom.id).maxAttempts, 1);
  assert.equal(q2.get(defaulted.id).maxAttempts, 3);
  const l1 = q2.claim('w1')!;
  assert.equal(l1.jobId, custom.id);
  assert.equal(q2.fail(l1, 'boom').status, 'dead');
});

test('PermanentError moves a job straight to dead without retrying', () => {
  const { clock, queue } = setup(5_000, { maxAttempts: 3, baseDelayMs: 1_000 });
  queue.enqueue('invoice', { id: 9 });
  const lease = queue.claim('w1')!;
  const dead = queue.fail(lease, new PermanentError('deleted customer'));
  assert.equal(dead.status, 'dead');
  assert.equal(dead.attempts, 1);
  assert.equal(dead.deadAt, clock.now());
  assert.equal(dead.error, 'deleted customer');
  assert.equal(queue.claim('w1'), null);
});

test('expired lease counts as a failed attempt at lease.expiresAt across all readers', () => {
  const { clock, queue } = setup(5_000, { maxAttempts: 2, baseDelayMs: 1_000, maxDelayMs: 60_000 });
  const job = queue.enqueue('invoice', {}, { dedupeKey: 'inv-expired' });
  const l1 = queue.claim('w1')!;
  assert.equal(l1.expiresAt, 1_005_000);

  // At exact expiry, get/list/stats/claim see retry with backoff from lease.expiresAt.
  clock.set(1_005_000);
  assert.equal(queue.claim('w2'), null);
  const afterFirstExpiry = queue.get(job.id);
  assert.equal(afterFirstExpiry.status, 'queued');
  assert.equal(afterFirstExpiry.attempts, 1);
  assert.equal(afterFirstExpiry.runAt, 1_006_000);
  assert.equal(afterFirstExpiry.error, 'lease expired');
  assert.equal(afterFirstExpiry.lease, undefined);
  assert.equal(queue.stats().queued, 1);
  assert.equal(queue.list({ status: 'queued' }).length, 1);

  // Claim attempt 2 once backoff elapses, then let it expire well past lease.expiresAt.
  clock.set(1_006_000);
  const l2 = queue.claim('w2')!;
  assert.equal(l2.job.attempts, 2);
  assert.equal(l2.expiresAt, 1_011_000);

  clock.set(1_050_000);
  const dead = queue.deadLetters();
  assert.equal(dead.length, 1);
  assert.equal(dead[0].id, job.id);
  assert.equal(dead[0].status, 'dead');
  assert.equal(dead[0].deadAt, 1_011_000);
  assert.equal(dead[0].error, 'lease expired');
  assert.equal(queue.stats().dead, 1);

  // Dead job no longer blocks dedupeKey.
  const replacement = queue.enqueue('invoice', {}, { dedupeKey: 'inv-expired' });
  assert.notEqual(replacement.id, job.id);
});

test('stale leases throw StaleLeaseError and change nothing', () => {
  const { clock, queue } = setup(5_000, { maxAttempts: 3, baseDelayMs: 1_000 });
  const job = queue.enqueue('invoice', { n: 1 });
  const l1 = queue.claim('w1')!;

  // Expired lease before any other worker claims it.
  clock.advance(5_000);
  assert.throws(() => queue.complete(l1, 'late'), StaleLeaseError);
  assert.throws(() => queue.fail(l1, new Error('late')), StaleLeaseError);
  assert.throws(() => queue.extend(l1, 5_000), StaleLeaseError);
  assert.throws(() => queue.complete(l1, 'late'), JobStateError);

  // After backoff, another worker takes over and finishes the job.
  clock.advance(1_000);
  const l2 = queue.claim('w2')!;
  assert.notEqual(l2.token, l1.token);
  assert.throws(() => queue.complete(l1, 'wrong'), StaleLeaseError);
  assert.throws(() => queue.fail(l1, new Error('wrong')), StaleLeaseError);
  assert.throws(() => queue.extend(l1, 5_000), StaleLeaseError);
  const done = queue.complete(l2, { sent: true });
  assert.equal(done.status, 'done');
  assert.equal(done.error, undefined);
  assert.deepEqual(queue.get(job.id).result, { sent: true });
  assert.throws(() => queue.complete(l2, null), StaleLeaseError);
});

test('deadLetters sorts by deadAt then id and requeue resets the job', () => {
  const { clock, queue } = setup(5_000, { maxAttempts: 1, baseDelayMs: 1_000 });
  const a = queue.enqueue('invoice', { n: 1 });
  const b = queue.enqueue('invoice', { n: 2 });
  const c = queue.enqueue('invoice', { n: 3 });

  const la = queue.claim('w1')!;
  const lb = queue.claim('w1')!;
  const lc = queue.claim('w1')!;
  clock.advance(100);
  queue.fail(lb, 'err-b');
  queue.fail(lc, 'err-c');
  clock.advance(100);
  queue.fail(la, 'err-a');

  assert.deepEqual(
    queue.deadLetters().map((j) => j.id),
    [b.id, c.id, a.id],
  );

  clock.advance(500);
  const req = queue.requeue(b.id);
  assert.equal(req.status, 'queued');
  assert.equal(req.attempts, 0);
  assert.equal(req.maxAttempts, 1);
  assert.equal(req.runAt, clock.now());
  assert.equal(req.error, undefined);
  assert.equal(req.deadAt, undefined);

  assert.throws(() => queue.requeue(b.id), JobStateError);
  assert.throws(() => queue.requeue('job_missing'), UnknownJobError);
  const claimed = queue.claim('w2')!;
  assert.equal(claimed.jobId, b.id);
  assert.equal(claimed.job.attempts, 1);
  assert.equal(queue.complete(claimed, 'ok').status, 'done');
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

test('loads legacy logs without attempts/maxAttempts and converts failed to dead', () => {
  const path = tmp();
  appendFileSync(
    path,
    [
      JSON.stringify({ id: 'job_q', type: 'invoice', payload: {}, status: 'queued', enqueuedAt: 100, runAt: 100 }),
      JSON.stringify({
        id: 'job_r',
        type: 'invoice',
        payload: {},
        status: 'running',
        enqueuedAt: 100,
        runAt: 100,
        startedAt: 200,
        lease: { token: 'lease_1', workerId: 'w1', expiresAt: 5_000 },
      }),
      JSON.stringify({
        id: 'job_f',
        type: 'invoice',
        payload: { n: 3 },
        status: 'failed',
        enqueuedAt: 100,
        runAt: 100,
        startedAt: 200,
        finishedAt: 3_000,
        error: 'old boom',
      }),
    ].join('\n') + '\n',
  );

  const clock = new ManualClock(5_000);
  const q = new Queue(new FileStore(path), { clock, retry: { maxAttempts: 4, baseDelayMs: 1_000 } });

  const jq = q.get('job_q');
  assert.equal(jq.attempts, 0);
  assert.equal(jq.maxAttempts, 4);

  // Running legacy record had 1 attempt, expired at 5000, retries at 5000 + 1000 = 6000.
  const jr = q.get('job_r');
  assert.equal(jr.status, 'queued');
  assert.equal(jr.attempts, 1);
  assert.equal(jr.maxAttempts, 4);
  assert.equal(jr.runAt, 6_000);
  assert.equal(jr.error, 'lease expired');

  // Failed legacy record loads as dead with deadAt = finishedAt and can be requeued.
  const jf = q.get('job_f');
  assert.equal(jf.status, 'dead');
  assert.equal(jf.attempts, 0);
  assert.equal(jf.maxAttempts, 4);
  assert.equal(jf.deadAt, 3_000);
  assert.equal(jf.error, 'old boom');
  assert.deepEqual(q.deadLetters().map((j) => j.id), ['job_f']);

  const req = q.requeue('job_f');
  assert.equal(req.status, 'queued');
  assert.equal(req.attempts, 0);
  assert.equal(req.deadAt, undefined);
  assert.equal(req.error, undefined);
});

```


## File tests/worker.test.ts
```
import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  ManualClock,
  MemoryStore,
  PermanentError,
  Queue,
  StaleLeaseError,
  Worker,
  sequentialIds,
} from '../src/index.ts';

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

test('worker retries transient errors with attempt in JobContext and stops on PermanentError', async () => {
  const clock = new ManualClock(0);
  const queue = new Queue(new MemoryStore(), {
    clock,
    ids: sequentialIds(),
    retry: { maxAttempts: 3, baseDelayMs: 1_000, maxDelayMs: 10_000 },
  });
  const seenAttempts: number[] = [];
  const worker = new Worker(queue, {
    invoice: (_p, ctx) => {
      seenAttempts.push(ctx.attempt);
      if (ctx.attempt < 3) throw new Error(`mail blip ${ctx.attempt}`);
      return 'sent';
    },
    deleted: () => {
      throw new PermanentError('no customer');
    },
  });

  const inv = queue.enqueue('invoice', {});
  const del = queue.enqueue('deleted', {});

  const s1 = await worker.runOnce();
  assert.equal(s1?.status, 'queued');
  assert.equal(s1?.runAt, 1_000);

  const sDel = await worker.runOnce();
  assert.equal(sDel?.id, del.id);
  assert.equal(sDel?.status, 'dead');

  assert.equal(await worker.runOnce(), null);
  clock.advance(1_000);
  const s2 = await worker.runOnce();
  assert.equal(s2?.status, 'queued');
  assert.equal(s2?.runAt, 3_000);

  clock.advance(2_000);
  const s3 = await worker.runOnce();
  assert.equal(s3?.status, 'done');
  assert.deepEqual(seenAttempts, [1, 2, 3]);
  assert.equal(queue.get(inv.id).result, 'sent');
});

test('slow handler whose lease expired fails with StaleLeaseError without clobbering takeover', async () => {
  const clock = new ManualClock(0);
  const queue = new Queue(new MemoryStore(), {
    clock,
    ids: sequentialIds(),
    leaseMs: 1_000,
    retry: { maxAttempts: 3, baseDelayMs: 500 },
  });
  const job = queue.enqueue('invoice', {});

  let releaseSlow!: () => void;
  const slowWorker = new Worker(
    queue,
    {
      invoice: () =>
        new Promise((resolve) => {
          releaseSlow = () => resolve('stale-result');
        }),
    },
    { id: 'slow-w' },
  );
  const fastWorker = new Worker(queue, { invoice: () => 'fresh-result' }, { id: 'fast-w' });

  const slowRun = slowWorker.runOnce();
  clock.advance(1_500);
  const fastSettled = await fastWorker.runOnce();
  assert.equal(fastSettled?.status, 'done');
  assert.equal(fastSettled?.result, 'fresh-result');

  releaseSlow();
  await assert.rejects(slowRun, StaleLeaseError);
  assert.equal(queue.get(job.id).status, 'done');
  assert.equal(queue.get(job.id).result, 'fresh-result');
});

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 1.0, "metrics": {"visible": {"ran": 25, "failed": 0, "ok": true, "failing": []}, "hidden": {"ran": 14, "failed": 0, "ok": true, "failing": []}, "original_tests_kept": true}}, "commands_run": 5, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```