# Submission L-FEATURE-TS-A

## Reply to the user

Implemented the README’s **Retries and dead letters** behavior in `<project>`.

### What changed

- Added attempt counting, per-job `maxAttempts`, exponential backoff, `PermanentError`, terminal `dead` jobs, `deadLetters()`, and `requeue()` in [src/queue.ts:61](<project>/src/queue.ts:61).
- Expired leases are treated as failed attempts at `lease.expiresAt`, not at the later observation time, in [src/queue.ts:199](<project>/src/queue.ts:199).
- Added `StaleLeaseError` and `PermanentError` exports in [src/errors.ts:23](<project>/src/errors.ts:23).
- Stale leases cannot complete, fail, extend, or overwrite a replacement worker’s outcome.
- Added legacy JSONL migration in [src/store.ts](<project>/src/store.ts): missing attempts, missing `maxAttempts`, and old `failed` records are handled.
- Added `JobContext.attempt` in [src/worker.ts:43](<project>/src/worker.ts:43).
- Added CLI `dead` and `requeue` commands in [src/cli.ts:77](<project>/src/cli.ts:77); stats now report `dead=`.
- Updated [README.md:16](<project>/README.md:16) from a to-build specification into implemented documentation.
- Added twelve focused tests in [tests/retry.test.ts:26](<project>/tests/retry.test.ts:26).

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

## File src/cli.ts
```
#!/usr/bin/env node
// jobq --data jobs.jsonl <command>   (see README)
import { parseArgs } from 'node:util';
import { ManualClock, systemClock } from './clock.ts';
import { JobStateError, UnknownJobError } from './errors.ts';
import { deadLetterTable, jobDetail, jobTable, statsLine } from './format.ts';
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
        out(deadLetterTable(queue.deadLetters()));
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

/** The lease no longer owns its job because it expired, was replaced, or already settled. */
export class StaleLeaseError extends JobStateError {
  constructor(jobId: string, message = 'lease is stale') {
    super(jobId, message);
    this.name = 'StaleLeaseError';
  }
}

/** A handler error that must not be retried. */
export class PermanentError extends Error {
  constructor(message: string) {
    super(message);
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

export function deadLetterTable(jobs: readonly JobRecord[]): string {
  const rows = [['ID', 'TYPE', 'ATTEMPTS', 'ERROR']];
  for (const j of jobs) rows.push([j.id, j.type, String(j.attempts), clip(j.error ?? '', 60)]);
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
export { Queue, type QueueOptions, type RetryOptions } from './queue.ts';
export { FileStore, MemoryStore, type JobStore } from './store.ts';
export type { EnqueueOptions, JobRecord, JobStatus, Lease, ListFilter, Stats } from './types.ts';
export { Worker, type Handler, type JobContext, type WorkerOptions } from './worker.ts';

```


## File src/queue.ts
```
import { systemClock, type Clock } from './clock.ts';
import { JobStateError, PermanentError, StaleLeaseError, UnknownJobError, errorMessage } from './errors.ts';
import { randomIds, type IdSource } from './ids.ts';
import type { JobStore } from './store.ts';
import { JOB_STATUSES, type EnqueueOptions, type JobRecord, type Lease, type ListFilter, type Stats } from './types.ts';

export interface RetryOptions {
  /** Total attempts allowed, first run included. */
  maxAttempts?: number;
  /** Delay after the first failed attempt; each later transient failure doubles it. */
  baseDelayMs?: number;
  /** Upper bound for the retry delay. */
  maxDelayMs?: number;
}

export interface QueueOptions {
  clock?: Clock;
  ids?: IdSource;
  /** How long a claim is valid. A worker that has not finished by then loses the job to the next claim. */
  leaseMs?: number;
  retry?: RetryOptions;
}

interface ResolvedRetryOptions {
  maxAttempts: number;
  baseDelayMs: number;
  maxDelayMs: number;
}

function positiveInteger(value: number, name: string): void {
  if (!Number.isInteger(value) || value < 1) throw new RangeError(`${name} must be a positive integer`);
}

function nonNegativeNumber(value: number, name: string): void {
  if (!Number.isFinite(value) || value < 0) throw new RangeError(`${name} must be a non-negative number`);
}

export class Queue {
  readonly store: JobStore;
  readonly clock: Clock;
  readonly leaseMs: number;
  readonly retry: ResolvedRetryOptions;
  #ids: IdSource;

  constructor(store: JobStore, opts: QueueOptions = {}) {
    this.store = store;
    this.clock = opts.clock ?? systemClock;
    this.#ids = opts.ids ?? randomIds;
    this.leaseMs = opts.leaseMs ?? 30_000;
    this.retry = {
      maxAttempts: opts.retry?.maxAttempts ?? 3,
      baseDelayMs: opts.retry?.baseDelayMs ?? 1_000,
      maxDelayMs: opts.retry?.maxDelayMs ?? 60_000,
    };
    if (!(this.leaseMs > 0)) throw new RangeError('leaseMs must be positive');
    positiveInteger(this.retry.maxAttempts, 'retry.maxAttempts');
    nonNegativeNumber(this.retry.baseDelayMs, 'retry.baseDelayMs');
    nonNegativeNumber(this.retry.maxDelayMs, 'retry.maxDelayMs');
  }

  enqueue(type: string, payload: unknown, opts: EnqueueOptions = {}): JobRecord {
    if (!type) throw new TypeError('job type must be a non-empty string');
    if (opts.runAt !== undefined && opts.delayMs !== undefined) throw new TypeError('give runAt or delayMs, not both');
    const maxAttempts = opts.maxAttempts ?? this.retry.maxAttempts;
    positiveInteger(maxAttempts, 'maxAttempts');
    const now = this.clock.now();
    if (opts.dedupeKey !== undefined) {
      const twin = this.#recordsAt(now).find((j) => j.dedupeKey === opts.dedupeKey && (j.status === 'queued' || j.status === 'running'));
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
    const ready = this.#recordsAt(now)
      .filter((j) => !types || types.includes(j.type))
      .filter((j) => j.status === 'queued' && j.runAt <= now)
      .sort((a, b) => a.runAt - b.runAt || a.enqueuedAt - b.enqueuedAt || a.id.localeCompare(b.id));
    const job = ready[0];
    if (!job) return null;
    const lease = { token: this.#ids.next('lease'), workerId, expiresAt: now + this.leaseMs };
    const claimed: JobRecord = { ...job, status: 'running', lease, startedAt: now, attempts: job.attempts + 1 };
    this.store.put(claimed);
    return { jobId: job.id, ...lease, job: claimed };
  }

  complete(lease: Lease, result?: unknown): JobRecord {
    const job = this.#running(lease);
    const done: JobRecord = {
      ...job,
      status: 'done',
      finishedAt: this.clock.now(),
      result,
      lease: undefined,
      error: undefined,
      deadAt: undefined,
    };
    this.store.put(done);
    return done;
  }

  fail(lease: Lease, error: unknown): JobRecord {
    const job = this.#running(lease);
    const failed = this.#failure(job, errorMessage(error), this.clock.now(), error instanceof PermanentError);
    this.store.put(failed);
    return failed;
  }

  /** Push a running job's lease out, for handlers that know they need longer. */
  extend(lease: Lease, ms = this.leaseMs): Lease {
    if (!Number.isFinite(ms) || ms <= 0) throw new RangeError('lease extension must be a positive number of milliseconds');
    const job = this.#running(lease);
    const expiresAt = this.clock.now() + ms;
    const next = { ...job, lease: { ...job.lease!, expiresAt } };
    this.store.put(next);
    return { ...lease, expiresAt, job: next };
  }

  get(id: string): JobRecord {
    this.#recordsAt(this.clock.now());
    const job = this.store.get(id);
    if (!job) throw new UnknownJobError(id);
    return this.#normalize(job);
  }

  list(filter: ListFilter = {}): JobRecord[] {
    return this.#recordsAt(this.clock.now())
      .filter((j) => (!filter.status || j.status === filter.status) && (!filter.type || j.type === filter.type))
      .sort((a, b) => a.enqueuedAt - b.enqueuedAt || a.id.localeCompare(b.id));
  }

  stats(): Stats {
    const out = Object.fromEntries(JOB_STATUSES.map((s) => [s, 0])) as Stats;
    for (const j of this.#recordsAt(this.clock.now())) out[j.status]++;
    return out;
  }

  /** Dead jobs, oldest death first. */
  deadLetters(): JobRecord[] {
    return this.#recordsAt(this.clock.now())
      .filter((j) => j.status === 'dead')
      .sort((a, b) => (a.deadAt ?? 0) - (b.deadAt ?? 0) || a.id.localeCompare(b.id));
  }

  /** Give a dead job a fresh first attempt. */
  requeue(id: string): JobRecord {
    const now = this.clock.now();
    this.#recordsAt(now);
    const stored = this.store.get(id);
    if (!stored) throw new UnknownJobError(id);
    const job = this.#normalize(stored);
    if (job.status !== 'dead') throw new JobStateError(job.id, `is ${job.status}, not dead`);
    const fresh: JobRecord = {
      ...job,
      status: 'queued',
      attempts: 0,
      runAt: now,
      lease: undefined,
      startedAt: undefined,
      finishedAt: undefined,
      deadAt: undefined,
      result: undefined,
      error: undefined,
    };
    this.store.put(fresh);
    return fresh;
  }

  #running(lease: Lease): JobRecord {
    const now = this.clock.now();
    const stored = this.store.get(lease.jobId);
    if (!stored) throw new UnknownJobError(lease.jobId);
    const job = this.#normalize(stored);
    if (job.status !== 'running' || job.lease?.token !== lease.token || job.lease.expiresAt <= now) {
      throw new StaleLeaseError(job.id);
    }
    return job;
  }

  #recordsAt(now: number): JobRecord[] {
    this.#settleExpiredLeases(now);
    return this.store.all().map((j) => this.#normalize(j));
  }

  #settleExpiredLeases(now: number): void {
    for (const raw of this.store.all()) {
      const job = this.#normalize(raw);
      if (job.status === 'running' && job.lease !== undefined && job.lease.expiresAt <= now) {
        this.store.put(this.#failure(job, 'lease expired', job.lease.expiresAt, false));
      }
    }
  }

  #failure(job: JobRecord, message: string, at: number, permanent: boolean): JobRecord {
    const settled = { ...job, finishedAt: at, error: message, lease: undefined };
    if (permanent || job.attempts >= job.maxAttempts) {
      return { ...settled, status: 'dead', deadAt: at };
    }
    return { ...settled, status: 'queued', runAt: at + this.#backoffMs(job.attempts) };
  }

  #backoffMs(attempt: number): number {
    if (this.retry.baseDelayMs === 0) return 0;
    const uncapped = this.retry.baseDelayMs * 2 ** (attempt - 1);
    return uncapped === Infinity ? this.retry.maxDelayMs : Math.min(this.retry.maxDelayMs, uncapped);
  }

  #normalize(job: JobRecord): JobRecord {
    const legacyFailed = (job.status as string) === 'failed';
    return {
      ...job,
      status: legacyFailed ? 'dead' : job.status,
      attempts: job.attempts ?? (job.status === 'running' ? 1 : 0),
      maxAttempts: job.maxAttempts ?? this.retry.maxAttempts,
      ...(legacyFailed && { deadAt: job.deadAt ?? job.finishedAt }),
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
  const r = raw as Record<string, unknown>;
  for (const key of ['id', 'type'] as const) {
    if (typeof r[key] !== 'string' || !r[key]) throw new Error(`${where}: ${key} must be a non-empty string`);
  }
  if (typeof r.status !== 'string' || !STATUSES.has(r.status)) throw new Error(`${where}: unknown status ${String(r.status)}`);
  for (const key of ['enqueuedAt', 'runAt'] as const) {
    if (typeof r[key] !== 'number' || !Number.isFinite(r[key])) throw new Error(`${where}: ${key} must be a number`);
  }
  if (r.attempts !== undefined && (!Number.isInteger(r.attempts) || (r.attempts as number) < 0)) {
    throw new Error(`${where}: attempts must be a non-negative integer`);
  }
  if (r.maxAttempts !== undefined && (!Number.isInteger(r.maxAttempts) || (r.maxAttempts as number) < 1)) {
    throw new Error(`${where}: maxAttempts must be a positive integer`);
  }
  const legacyFailed = r.status === 'failed';
  const status = legacyFailed ? 'dead' : r.status;
  const attempts = r.attempts ?? (status === 'running' ? 1 : 0);
  const migrated: Record<string, unknown> = { ...r, status, attempts };
  if (legacyFailed) migrated.deadAt = r.finishedAt;
  return migrated as unknown as JobRecord;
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

/** One job as it is stored. Times are epoch milliseconds from the queue's clock. */
export interface JobRecord {
  id: string;
  type: string;
  payload: unknown;
  status: JobStatus;
  enqueuedAt: number;
  /** The job may not be claimed before this time. */
  runAt: number;
  /** Claims so far, including the current claim while the job is running. */
  attempts: number;
  /** Total attempts allowed, first run included. */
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
  /** Total attempts allowed for this job, first run included. */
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
  lease: Lease;
  /** The 1-based number of this attempt. */
  attempt: number;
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
      lease,
      attempt: lease.job.attempts,
      extend: (ms) => {
        lease = this.queue.extend(lease!, ms);
        ctx.lease = lease;
      },
    };
    let result: unknown;
    try {
      result = await handler(lease.job.payload, ctx);
    } catch (err) {
      const failed = this.queue.fail(lease, err);
      this.#onSettled?.(failed);
      return failed;
    }
    const done = this.queue.complete(lease, result);
    this.#onSettled?.(done);
    return done;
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
});

```


## File tests/queue.test.ts
```
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { JobStateError, ManualClock, MemoryStore, Queue, UnknownJobError, sequentialIds } from '../src/index.ts';

function setup(leaseMs = 5_000) {
  const clock = new ManualClock(1_000_000);
  const queue = new Queue(new MemoryStore(), { clock, ids: sequentialIds(), leaseMs });
  return { clock, queue };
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

```


## File tests/retry.test.ts
```
import assert from 'node:assert/strict';
import { appendFileSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { main } from '../src/cli.ts';
import {
  FileStore,
  JobStateError,
  ManualClock,
  MemoryStore,
  PermanentError,
  Queue,
  StaleLeaseError,
  UnknownJobError,
  Worker,
  sequentialIds,
} from '../src/index.ts';

function setup(retry?: { maxAttempts?: number; baseDelayMs?: number; maxDelayMs?: number }, leaseMs = 5_000) {
  const clock = new ManualClock(10_000);
  const queue = new Queue(new MemoryStore(), { clock, ids: sequentialIds(), leaseMs, retry });
  return { clock, queue };
}

test('jobs record attempts and maxAttempts, with a per-job override', () => {
  const { queue } = setup({ maxAttempts: 4 });
  const standard = queue.enqueue('invoice', { n: 1 });
  const custom = queue.enqueue('invoice', { n: 2 }, { maxAttempts: 7 });
  assert.equal(standard.attempts, 0);
  assert.equal(standard.maxAttempts, 4);
  assert.equal(custom.maxAttempts, 7);
  assert.equal(queue.claim('w1')?.job.attempts, 1);
});

test('a transient failure retries with exponential backoff', () => {
  const { clock, queue } = setup({ maxAttempts: 3, baseDelayMs: 1_000, maxDelayMs: 60_000 });
  const job = queue.enqueue('invoice', { n: 1 });
  const first = queue.claim('w1')!;
  const retry = queue.fail(first, new Error('smtp down'));
  assert.equal(retry.status, 'queued');
  assert.equal(retry.runAt, 11_000);
  assert.equal(retry.error, 'smtp down');
  assert.equal(retry.finishedAt, 10_000);
  assert.equal(queue.claim('w1'), null);
  clock.advance(999);
  assert.equal(queue.claim('w1'), null);
  clock.advance(1);
  const second = queue.claim('w1')!;
  assert.equal(second.jobId, job.id);
  assert.equal(second.job.attempts, 2);
  const again = queue.fail(second, new Error('smtp down again'));
  assert.equal(again.runAt, 13_000);
});

test('backoff is capped and the final failure dead-letters the job', () => {
  const { clock, queue } = setup({ maxAttempts: 2, baseDelayMs: 10_000, maxDelayMs: 1_500 });
  const job = queue.enqueue('invoice', { n: 1 });
  assert.equal(queue.fail(queue.claim('w1')!, new Error('temporary')).runAt, 11_500);
  clock.advance(1_500);
  const last = queue.fail(queue.claim('w1')!, new Error('still down'));
  assert.equal(last.status, 'dead');
  assert.equal(last.attempts, 2);
  assert.equal(last.deadAt, 11_500);
  assert.equal(last.error, 'still down');
  assert.deepEqual(queue.deadLetters().map((j) => j.id), [job.id]);
});

test('PermanentError dead-letters immediately', () => {
  const { queue } = setup({ maxAttempts: 5 });
  queue.enqueue('invoice', { n: 1 });
  const dead = queue.fail(queue.claim('w1')!, new PermanentError('customer deleted'));
  assert.equal(dead.status, 'dead');
  assert.equal(dead.attempts, 1);
  assert.equal(dead.error, 'customer deleted');
});

test('an expired lease is a failed attempt timed at the lease expiry', () => {
  const { clock, queue } = setup({ maxAttempts: 2, baseDelayMs: 5_000 }, 1_000);
  const job = queue.enqueue('invoice', { n: 1 });
  queue.claim('w1');
  clock.advance(1_500);
  const seen = queue.get(job.id);
  assert.equal(seen.status, 'queued');
  assert.equal(seen.error, 'lease expired');
  assert.equal(seen.finishedAt, 11_000);
  assert.equal(seen.runAt, 16_000);
  assert.equal(queue.claim('w2'), null);
  clock.set(16_000);
  const second = queue.claim('w2')!;
  assert.equal(second.job.attempts, 2);
  clock.set(17_000);
  const dead = queue.get(job.id);
  assert.equal(dead.status, 'dead');
  assert.equal(dead.deadAt, 17_000);
  assert.equal(dead.error, 'lease expired');
});

test('a stale lease cannot complete, fail, extend, or overwrite its replacement', () => {
  const { clock, queue } = setup({ maxAttempts: 3, baseDelayMs: 0 }, 1_000);
  const job = queue.enqueue('invoice', { n: 1 });
  const oldLease = queue.claim('w1')!;
  clock.set(11_000);
  assert.throws(() => queue.complete(oldLease, { bad: true }), StaleLeaseError);
  const replacement = queue.claim('w2')!;
  assert.notEqual(replacement.token, oldLease.token);
  queue.complete(replacement, { pdf: 'real.pdf' });
  assert.throws(() => queue.complete(oldLease, { bad: true }), StaleLeaseError);
  assert.throws(() => queue.fail(oldLease, new Error('late failure')), StaleLeaseError);
  assert.throws(() => queue.extend(oldLease, 1_000), StaleLeaseError);
  const done = queue.get(job.id);
  assert.equal(done.status, 'done');
  assert.deepEqual(done.result, { pdf: 'real.pdf' });
});


test('stored per-job maxAttempts survives a restart with a different queue default', () => {
  const path = join(mkdtempSync(join(tmpdir(), 'jobq-retry-store-')), 'jobs.jsonl');
  const clock = new ManualClock(0);
  const first = new Queue(new FileStore(path), { clock, ids: sequentialIds(), retry: { maxAttempts: 5 } });
  const job = first.enqueue('invoice', { n: 1 }, { maxAttempts: 2 });
  first.fail(first.claim('w1')!, new Error('smtp down'));
  clock.advance(1_000);
  const second = new Queue(new FileStore(path), { clock, retry: { maxAttempts: 5 } });
  assert.equal(second.get(job.id).maxAttempts, 2);
  const dead = second.fail(second.claim('w2')!, new Error('smtp still down'));
  assert.equal(dead.status, 'dead');
  assert.equal(dead.attempts, 2);
});

test('list, stats and deadLetters all materialize expired leases', () => {
  const { clock, queue } = setup({ maxAttempts: 1 }, 1_000);
  const job = queue.enqueue('invoice', { n: 1 });
  queue.claim('w1');
  clock.set(11_000);
  assert.equal(queue.list({ status: 'dead' })[0]?.id, job.id);
  assert.equal(queue.stats().dead, 1);
  assert.equal(queue.deadLetters()[0]?.deadAt, 11_000);
});

test('deadLetters are oldest first and requeue gives a fresh start', () => {
  const { clock, queue } = setup({ maxAttempts: 1 });
  const first = queue.enqueue('invoice', { n: 1 });
  queue.fail(queue.claim('w1')!, new Error('first'));
  clock.advance(10);
  const second = queue.enqueue('invoice', { n: 2 });
  queue.fail(queue.claim('w1')!, new Error('second'));
  assert.deepEqual(queue.deadLetters().map((j) => j.id), [first.id, second.id]);
  const fresh = queue.requeue(first.id);
  assert.equal(fresh.status, 'queued');
  assert.equal(fresh.attempts, 0);
  assert.equal(fresh.runAt, clock.now());
  assert.equal(fresh.error, undefined);
  assert.equal(fresh.deadAt, undefined);
  assert.throws(() => queue.requeue(first.id), JobStateError);
  assert.throws(() => queue.requeue('job_9999'), UnknownJobError);
});

test('the worker passes the 1-based attempt and a later success clears the error', async () => {
  const { clock, queue } = setup({ maxAttempts: 3, baseDelayMs: 1_000 });
  const attempts: number[] = [];
  const worker = new Worker(queue, {
    invoice: (_payload, ctx) => {
      attempts.push(ctx.attempt);
      if (ctx.attempt === 1) throw new Error('smtp down');
      return { sent: true };
    },
  });
  queue.enqueue('invoice', { n: 1 });
  const first = await worker.runOnce();
  assert.equal(first?.status, 'queued');
  clock.advance(1_000);
  const second = await worker.runOnce();
  assert.equal(second?.status, 'done');
  assert.equal(second?.error, undefined);
  assert.deepEqual(attempts, [1, 2]);
});

test('old file-store logs load with migrated attempts, defaults, and dead status', () => {
  const path = join(mkdtempSync(join(tmpdir(), 'jobq-old-')), 'jobs.jsonl');
  const rows = [
    { id: 'job_oldq', type: 'invoice', payload: null, status: 'queued', enqueuedAt: 0, runAt: 0 },
    {
      id: 'job_oldr',
      type: 'invoice',
      payload: null,
      status: 'running',
      enqueuedAt: 0,
      runAt: 0,
      lease: { token: 'lease_old', workerId: 'w1', expiresAt: 20_000 },
    },
    { id: 'job_oldf', type: 'invoice', payload: null, status: 'failed', enqueuedAt: 0, runAt: 0, finishedAt: 42, error: 'smtp' },
  ];
  appendFileSync(path, rows.map((r) => JSON.stringify(r) + '\n').join(''));
  const queue = new Queue(new FileStore(path), {
    clock: new ManualClock(0),
    retry: { maxAttempts: 5, baseDelayMs: 100, maxDelayMs: 1_000 },
  });
  assert.equal(queue.get('job_oldq').attempts, 0);
  assert.equal(queue.get('job_oldq').maxAttempts, 5);
  assert.equal(queue.get('job_oldr').attempts, 1);
  assert.equal(queue.get('job_oldr').maxAttempts, 5);
  const failed = queue.get('job_oldf');
  assert.equal(failed.status, 'dead');
  assert.equal(failed.deadAt, 42);
});

function cli(...args: string[]) {
  const out: string[] = [];
  const err: string[] = [];
  const code = main(args, (s) => out.push(s), (s) => err.push(s));
  return { code, out: out.join('\n'), err: err.join('\n') };
}

test('CLI reports, lists and requeues dead letters', () => {
  const data = join(mkdtempSync(join(tmpdir(), 'jobq-cli-retry-')), 'jobs.jsonl');
  const queue = new Queue(new FileStore(data), {
    clock: new ManualClock(100),
    ids: sequentialIds(),
    retry: { maxAttempts: 1 },
  });
  const job = queue.enqueue('invoice', { n: 4 });
  queue.fail(queue.claim('w1')!, new Error('smtp down'));
  const stats = cli('--data', data, 'stats');
  assert.equal(stats.code, 0);
  assert.match(stats.out, /dead=1/);
  assert.doesNotMatch(stats.out, /failed=/);
  const dead = cli('--data', data, 'dead');
  assert.equal(dead.code, 0);
  assert.match(dead.out, /ID\s+TYPE\s+ATTEMPTS\s+ERROR/);
  assert.match(dead.out, new RegExp(`${job.id}\\s+invoice\\s+1\\s+smtp down`));
  const requeue = cli('--data', data, 'requeue', job.id);
  assert.equal(requeue.code, 0);
  assert.equal(requeue.out, job.id);
  assert.equal(cli('--data', data, 'requeue', job.id).code, 1);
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

```


## File tests/worker.test.ts
```
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ManualClock, MemoryStore, Queue, Worker, sequentialIds } from '../src/index.ts';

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

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 1.0, "metrics": {"visible": {"ran": 27, "failed": 0, "ok": true, "failing": []}, "hidden": {"ran": 14, "failed": 0, "ok": true, "failing": []}, "original_tests_kept": true}}, "commands_run": 23, "agent_sandbox_calls": 1, "sandbox_refusals_seen": 0, "git_calls": 0}
```