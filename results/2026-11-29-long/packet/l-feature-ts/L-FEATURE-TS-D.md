# Submission L-FEATURE-TS-D

## Reply to the user

Implemented the README’s “Retries and dead letters” contract in `<project>`.

## What changed

- Job state now uses `dead` instead of `failed`, with `attempts`, `maxAttempts`, and `deadAt` in the job record. [src/types.ts:1](<project>/src/types.ts:1)
- Added exported `PermanentError` and `StaleLeaseError`. [src/errors.ts:22](<project>/src/errors.ts:22)
- `Queue` now supports retry defaults, per-job `maxAttempts`, capped exponential backoff, lazy expired-lease reconciliation, stale-lease protection, `deadLetters()`, and `requeue()`. [src/queue.ts:60](<project>/src/queue.ts:60)
- Failure transitions are centralized in one state-transition helper. [src/queue.ts:204](<project>/src/queue.ts:204)
- `FileStore` migrates old logs at the boundary. Missing `attempts` is filled, missing `maxAttempts` remains governed by the queue default, and old `failed` records become `dead`. [src/store.ts:87](<project>/src/store.ts:87)
- Handlers receive the 1-based `ctx.attempt`. Worker settlement errors are no longer misclassified as handler errors. [src/worker.ts:7](<project>/src/worker.ts:7)
- Added the `dead` and `requeue` CLI commands and `dead=` stats. [src/cli.ts:77](<project>/src/cli.ts:77)
- Updated the README from a to-do specification into operating documentation. [README.md:18](<project>/README.md:18)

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

export class StaleLeaseError extends JobStateError {
  constructor(jobId: string) {
    super(jobId, 'lease is stale');
    this.name = 'StaleLeaseError';
  }
}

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
export { Queue, type QueueOptions, type RetryOptions } from './queue.ts';
export { FileStore, MemoryStore, type JobStore } from './store.ts';
export type { EnqueueOptions, JobRecord, JobStatus, Lease, ListFilter, Stats, StoredJobRecord } from './types.ts';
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
  type Stats,
  type StoredJobRecord,
} from './types.ts';

export interface RetryOptions {
  maxAttempts?: number;
  baseDelayMs?: number;
  maxDelayMs?: number;
}

export interface QueueOptions {
  clock?: Clock;
  ids?: IdSource;
  /** How long a claim is valid. A worker that has not finished by then loses the job to the next claim. */
  leaseMs?: number;
  retry?: RetryOptions;
}

type RetryPolicy = Required<RetryOptions>;

export class Queue {
  readonly store: JobStore;
  readonly clock: Clock;
  readonly leaseMs: number;
  readonly retry: RetryPolicy;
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
      throw new RangeError('retry.baseDelayMs must be a non-negative number');
    }
    if (!Number.isFinite(this.retry.maxDelayMs) || this.retry.maxDelayMs < 0) {
      throw new RangeError('retry.maxDelayMs must be a non-negative number');
    }
  }

  enqueue(type: string, payload: unknown, opts: EnqueueOptions = {}): JobRecord {
    if (!type) throw new TypeError('job type must be a non-empty string');
    if (opts.runAt !== undefined && opts.delayMs !== undefined) throw new TypeError('give runAt or delayMs, not both');
    const maxAttempts = opts.maxAttempts ?? this.retry.maxAttempts;
    if (!Number.isInteger(maxAttempts) || maxAttempts < 1) throw new RangeError('maxAttempts must be a positive integer');
    this.#reconcileExpiredLeases();
    if (opts.dedupeKey !== undefined) {
      const twin = this.store.all().find((j) => j.dedupeKey === opts.dedupeKey && (j.status === 'queued' || j.status === 'running'));
      if (twin) return this.#forCaller(twin);
    }
    const now = this.clock.now();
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
    this.#reconcileExpiredLeases();
    const now = this.clock.now();
    const ready = this.store
      .all()
      .filter((j) => !types || types.includes(j.type))
      .filter((j) => j.status === 'queued' && j.runAt <= now)
      .sort((a, b) => a.runAt - b.runAt || a.enqueuedAt - b.enqueuedAt || a.id.localeCompare(b.id));
    const job = ready[0];
    if (!job) return null;
    const lease = { token: this.#ids.next('lease'), workerId, expiresAt: now + this.leaseMs };
    const claimed: StoredJobRecord = {
      ...job,
      status: 'running',
      attempts: job.attempts + 1,
      lease,
      startedAt: now,
    };
    delete claimed.finishedAt;
    delete claimed.result;
    this.store.put(claimed);
    return { jobId: job.id, ...lease, job: this.#forCaller(claimed) };
  }

  complete(lease: Lease, result?: unknown): JobRecord {
    const job = this.#liveLease(lease);
    const done: StoredJobRecord = {
      ...job,
      status: 'done',
      finishedAt: this.clock.now(),
      result,
    };
    delete done.lease;
    delete done.error;
    delete done.deadAt;
    this.store.put(done);
    return this.#forCaller(done);
  }

  fail(lease: Lease, error: unknown): JobRecord {
    const job = this.#liveLease(lease);
    const failed = this.#settleFailure(job, error, this.clock.now(), error instanceof PermanentError);
    this.store.put(failed);
    return this.#forCaller(failed);
  }

  /** Push a running job's lease out, for handlers that know they need longer. */
  extend(lease: Lease, ms = this.leaseMs): Lease {
    const job = this.#liveLease(lease);
    const expiresAt = this.clock.now() + ms;
    const next: StoredJobRecord = { ...job, lease: { ...job.lease!, expiresAt } };
    this.store.put(next);
    return { ...lease, expiresAt, job: this.#forCaller(next) };
  }

  get(id: string): JobRecord {
    this.#reconcileExpiredLeases();
    const job = this.store.get(id);
    if (!job) throw new UnknownJobError(id);
    return this.#forCaller(job);
  }

  list(filter: ListFilter = {}): JobRecord[] {
    this.#reconcileExpiredLeases();
    return this.store
      .all()
      .filter((j) => (!filter.status || j.status === filter.status) && (!filter.type || j.type === filter.type))
      .sort((a, b) => a.enqueuedAt - b.enqueuedAt || a.id.localeCompare(b.id))
      .map((j) => this.#forCaller(j));
  }

  stats(): Stats {
    this.#reconcileExpiredLeases();
    const out = Object.fromEntries(JOB_STATUSES.map((s) => [s, 0])) as Stats;
    for (const j of this.store.all()) out[j.status]++;
    return out;
  }

  deadLetters(): JobRecord[] {
    this.#reconcileExpiredLeases();
    return this.store
      .all()
      .filter((j) => j.status === 'dead')
      .sort((a, b) => (a.deadAt ?? 0) - (b.deadAt ?? 0) || a.id.localeCompare(b.id))
      .map((j) => this.#forCaller(j));
  }

  requeue(id: string): JobRecord {
    this.#reconcileExpiredLeases();
    const job = this.store.get(id);
    if (!job) throw new UnknownJobError(id);
    if (job.status !== 'dead') throw new JobStateError(job.id, `is ${job.status}, not dead`);
    const requeued: StoredJobRecord = {
      ...job,
      status: 'queued',
      attempts: 0,
      runAt: this.clock.now(),
    };
    delete requeued.error;
    delete requeued.deadAt;
    delete requeued.lease;
    delete requeued.startedAt;
    delete requeued.finishedAt;
    delete requeued.result;
    this.store.put(requeued);
    return this.#forCaller(requeued);
  }

  #liveLease(lease: Lease): StoredJobRecord {
    const job = this.store.get(lease.jobId);
    if (!job) throw new UnknownJobError(lease.jobId);
    if (job.status !== 'running' || job.lease?.token !== lease.token || job.lease.expiresAt <= this.clock.now()) {
      throw new StaleLeaseError(lease.jobId);
    }
    return job;
  }

  #settleFailure(job: StoredJobRecord, error: unknown, failedAt: number, permanent: boolean): StoredJobRecord {
    const maxAttempts = job.maxAttempts ?? this.retry.maxAttempts;
    const settled: StoredJobRecord = {
      ...job,
      error: errorMessage(error),
    };
    delete settled.lease;
    delete settled.deadAt;
    if (!permanent && job.attempts < maxAttempts) {
      return { ...settled, status: 'queued', runAt: failedAt + this.#backoffMs(job.attempts) };
    }
    return { ...settled, status: 'dead', deadAt: failedAt, finishedAt: failedAt };
  }

  #backoffMs(attempt: number): number {
    return Math.min(this.retry.maxDelayMs, this.retry.baseDelayMs * 2 ** (attempt - 1));
  }

  #reconcileExpiredLeases(): void {
    const now = this.clock.now();
    for (const job of this.store.all()) {
      if (job.status !== 'running' || job.lease === undefined || job.lease.expiresAt > now) continue;
      this.store.put(this.#settleFailure(job, 'lease expired', job.lease.expiresAt, false));
    }
  }

  #forCaller(job: StoredJobRecord): JobRecord {
    return { ...job, maxAttempts: job.maxAttempts ?? this.retry.maxAttempts };
  }
}

```


## File src/store.ts
```
import { appendFileSync, existsSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import type { StoredJobRecord } from './types.ts';

export interface JobStore {
  get(id: string): StoredJobRecord | undefined;
  put(job: StoredJobRecord): void;
  all(): StoredJobRecord[];
}

/** Records are copied in and out so callers can never mutate stored state by accident. */
export class MemoryStore implements JobStore {
  #jobs = new Map<string, StoredJobRecord>();

  get(id: string): StoredJobRecord | undefined {
    const job = this.#jobs.get(id);
    return job && structuredClone(job);
  }

  put(job: StoredJobRecord): void {
    this.#jobs.set(job.id, structuredClone(job));
  }

  all(): StoredJobRecord[] {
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

  get(id: string): StoredJobRecord | undefined {
    return this.#mem.get(id);
  }

  put(job: StoredJobRecord): void {
    this.#mem.put(job);
    appendFileSync(this.path, JSON.stringify(job) + '\n');
    this.#lines++;
  }

  all(): StoredJobRecord[] {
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

function parseRecord(raw: unknown, where: string): StoredJobRecord {
  if (typeof raw !== 'object' || raw === null) throw new Error(`${where}: record is not an object`);
  const input = raw as Record<string, unknown>;
  for (const key of ['id', 'type'] as const) {
    if (typeof input[key] !== 'string' || !input[key]) throw new Error(`${where}: ${key} must be a non-empty string`);
  }
  if (typeof input.status !== 'string' || !STATUSES.has(input.status)) {
    throw new Error(`${where}: unknown status ${String(input.status)}`);
  }
  for (const key of ['enqueuedAt', 'runAt'] as const) {
    if (typeof input[key] !== 'number' || !Number.isFinite(input[key])) throw new Error(`${where}: ${key} must be a number`);
  }

  const legacyStatus = input.status;
  const r: Record<string, unknown> = { ...input };
  if (legacyStatus === 'failed') {
    r.status = 'dead';
    if (r.deadAt === undefined) r.deadAt = r.finishedAt;
  }
  if (r.attempts === undefined) r.attempts = legacyStatus === 'running' ? 1 : 0;
  if (typeof r.attempts !== 'number' || !Number.isInteger(r.attempts) || r.attempts < 0) {
    throw new Error(`${where}: attempts must be a non-negative integer`);
  }
  if (r.maxAttempts !== undefined && (typeof r.maxAttempts !== 'number' || !Number.isInteger(r.maxAttempts) || r.maxAttempts < 1)) {
    throw new Error(`${where}: maxAttempts must be a positive integer`);
  }
  return r as unknown as StoredJobRecord;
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

export type StoredJobRecord = Omit<JobRecord, 'maxAttempts'> & { maxAttempts?: number };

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
import { FileStore, ManualClock, Queue, sequentialIds } from '../src/index.ts';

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
  assert.match(cli('--data', data, 'stats').out, /dead=0/);
  assert.doesNotMatch(cli('--data', data, 'stats').out, /failed=/);
  assert.equal(cli('--data', data, 'show', 'job_nope').code, 1);
  assert.equal(cli('--data', data, 'frobnicate').code, 2);
});

test('dead lists dead letters and requeue requeues one', () => {
  const data = join(mkdtempSync(join(tmpdir(), 'jobq-cli-')), 'jobs.jsonl');
  const clock = new ManualClock(1_000);
  const queue = new Queue(new FileStore(data), {
    clock,
    ids: sequentialIds(),
    retry: { maxAttempts: 1 },
  });
  const job = queue.enqueue('invoice', { n: 4 });
  queue.fail(queue.claim('w1')!, new Error('smtp down'));

  const dead = cli('--data', data, '--now', '2000', 'dead');
  assert.equal(dead.code, 0);
  assert.match(dead.out, new RegExp(`${job.id}\\s+invoice\\s+1\\s+smtp down`));

  const requeued = cli('--data', data, '--now', '2000', 'requeue', job.id);
  assert.equal(requeued.code, 0);
  assert.equal(requeued.out, job.id);
  assert.equal(cli('--data', data, '--now', '2000', 'requeue', job.id).code, 1);
  assert.match(cli('--data', data, '--now', '2000', 'stats').out, /dead=0/);
  assert.match(cli('--data', data, '--now', '2000', 'show', job.id).out, /status:\s+queued/);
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
  const queue = new Queue(new MemoryStore(), { clock, ids: sequentialIds(), leaseMs, ...(retry && { retry }) });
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
  assert.throws(() => queue.complete(lease, null), StaleLeaseError);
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
  assert.equal(again?.job.attempts, 2);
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

test('a transient failure is retried with capped exponential backoff', () => {
  const { clock, queue } = setup(5_000, { maxAttempts: 4, baseDelayMs: 1_000, maxDelayMs: 3_000 });
  const job = queue.enqueue('invoice', { n: 1 });

  const first = queue.claim('w1')!;
  assert.equal(first.job.attempts, 1);
  assert.equal(first.job.maxAttempts, 4);
  queue.fail(first, new Error('smtp down'));
  let saved = queue.get(job.id);
  assert.equal(saved.status, 'queued');
  assert.equal(saved.attempts, 1);
  assert.equal(saved.error, 'smtp down');
  assert.equal(saved.runAt, clock.now() + 1_000);

  clock.advance(999);
  assert.equal(queue.claim('w1'), null);
  clock.advance(1);
  const second = queue.claim('w1')!;
  assert.equal(second.job.attempts, 2);
  queue.fail(second, new Error('smtp down again'));
  assert.equal(queue.get(job.id).runAt, clock.now() + 2_000);

  clock.advance(2_000);
  const third = queue.claim('w1')!;
  queue.fail(third, new Error('smtp down a third time'));
  saved = queue.get(job.id);
  assert.equal(saved.status, 'queued');
  assert.equal(saved.runAt, clock.now() + 3_000);
});

test('the last failure moves the job to dead letters', () => {
  const { clock, queue } = setup(5_000, { maxAttempts: 2, baseDelayMs: 1_000 });
  const job = queue.enqueue('invoice', { n: 1 });
  queue.fail(queue.claim('w1')!, new Error('smtp down'));
  assert.equal(queue.get(job.id).status, 'queued');
  clock.advance(1_000);
  const second = queue.claim('w1')!;
  const failedAt = clock.now();
  queue.fail(second, new Error('smtp still down'));
  const dead = queue.get(job.id);
  assert.equal(dead.status, 'dead');
  assert.equal(dead.attempts, 2);
  assert.equal(dead.deadAt, failedAt);
  assert.equal(dead.finishedAt, failedAt);
  assert.equal(dead.error, 'smtp still down');
  assert.deepEqual(queue.deadLetters().map((j) => j.id), [job.id]);
  assert.equal(queue.stats().dead, 1);
  assert.equal('failed' in queue.stats(), false);
});

test('a permanent error skips the remaining retries', () => {
  const { queue } = setup(5_000, { maxAttempts: 3 });
  const job = queue.enqueue('invoice', { n: 1 });
  queue.fail(queue.claim('w1')!, new PermanentError('customer deleted'));
  const dead = queue.get(job.id);
  assert.equal(dead.status, 'dead');
  assert.equal(dead.attempts, 1);
  assert.equal(dead.error, 'customer deleted');
});

test('enqueue can override maxAttempts for one job', () => {
  const { queue } = setup(5_000, { maxAttempts: 3, baseDelayMs: 1_000 });
  const once = queue.enqueue('invoice', { n: 1 }, { maxAttempts: 1 });
  const standard = queue.enqueue('invoice', { n: 2 });
  assert.equal(queue.get(once.id).maxAttempts, 1);
  assert.equal(queue.get(standard.id).maxAttempts, 3);
  queue.fail(queue.claim('w1')!, new Error('smtp down'));
  assert.equal(queue.get(once.id).status, 'dead');
  const next = queue.claim('w1')!;
  assert.equal(next.jobId, standard.id);
  queue.fail(next, new Error('smtp down'));
  assert.equal(queue.get(standard.id).status, 'queued');
});


test('stored maxAttempts does not change with a later queue default', () => {
  const clock = new ManualClock(1_000_000);
  const store = new MemoryStore();
  const firstQueue = new Queue(store, { clock, ids: sequentialIds(), retry: { maxAttempts: 3, baseDelayMs: 1_000 } });
  const job = firstQueue.enqueue('invoice', { n: 1 });

  const laterQueue = new Queue(store, { clock, retry: { maxAttempts: 1, baseDelayMs: 1_000 } });
  assert.equal(laterQueue.get(job.id).maxAttempts, 3);
  laterQueue.fail(laterQueue.claim('w1')!, new Error('smtp down'));
  assert.equal(laterQueue.get(job.id).status, 'queued');
});

test('an expired lease is visible as a retry without another claim', () => {
  const { clock, queue } = setup(5_000, { maxAttempts: 2, baseDelayMs: 10_000 });
  const job = queue.enqueue('invoice', { n: 1 });
  const lease = queue.claim('w1')!;
  clock.advance(5_000);

  const saved = queue.get(job.id);
  assert.equal(saved.status, 'queued');
  assert.equal(saved.attempts, 1);
  assert.equal(saved.error, 'lease expired');
  assert.equal(saved.runAt, lease.expiresAt + 10_000);
  assert.equal(queue.stats().running, 0);
  assert.equal(queue.stats().queued, 1);
  assert.deepEqual(queue.list({ status: 'queued' }).map((j) => j.id), [job.id]);
  assert.equal(queue.claim('w2'), null);

  clock.advance(10_000);
  assert.equal(queue.claim('w2')?.job.attempts, 2);
});

test('an expired lease on the last attempt is dead at the expiry time', () => {
  const { clock, queue } = setup(5_000, { maxAttempts: 1, baseDelayMs: 10_000 });
  const job = queue.enqueue('invoice', { n: 1 });
  const lease = queue.claim('w1')!;
  clock.advance(7_000);

  const dead = queue.get(job.id);
  assert.equal(dead.status, 'dead');
  assert.equal(dead.error, 'lease expired');
  assert.equal(dead.deadAt, lease.expiresAt);
  assert.equal(queue.stats().dead, 1);
  assert.deepEqual(queue.deadLetters().map((j) => j.id), [job.id]);
});

test('a stale lease cannot overwrite the worker that took over', () => {
  const { clock, queue } = setup(1_000, { maxAttempts: 3, baseDelayMs: 0 });
  const job = queue.enqueue('invoice', { n: 1 });
  const oldLease = queue.claim('w1')!;
  clock.advance(1_000);
  const newLease = queue.claim('w2')!;
  assert.equal(newLease.jobId, job.id);
  assert.notEqual(newLease.token, oldLease.token);

  assert.throws(() => queue.complete(oldLease, 'late'), StaleLeaseError);
  assert.throws(() => queue.fail(oldLease, new Error('late')), StaleLeaseError);
  assert.throws(() => queue.extend(oldLease), StaleLeaseError);
  assert.equal(queue.get(job.id).lease?.token, newLease.token);

  queue.complete(newLease, 'sent');
  assert.throws(() => queue.fail(oldLease, new Error('late')), StaleLeaseError);
  assert.equal(queue.get(job.id).status, 'done');
  assert.equal(queue.get(job.id).result, 'sent');
});

test('deadLetters are ordered by deadAt and requeue starts a dead job again', () => {
  const { clock, queue } = setup(5_000, { maxAttempts: 1 });
  const first = queue.enqueue('invoice', { n: 1 });
  const second = queue.enqueue('invoice', { n: 2 });
  queue.fail(queue.claim('w1')!, new Error('first down'));
  clock.advance(10);
  queue.fail(queue.claim('w1')!, new Error('second down'));
  assert.deepEqual(queue.deadLetters().map((j) => j.id), [first.id, second.id]);

  clock.advance(10);
  const requeued = queue.requeue(first.id);
  assert.equal(requeued.status, 'queued');
  assert.equal(requeued.attempts, 0);
  assert.equal(requeued.runAt, clock.now());
  assert.equal(requeued.error, undefined);
  assert.equal(requeued.deadAt, undefined);
  assert.deepEqual(queue.deadLetters().map((j) => j.id), [second.id]);
  assert.throws(() => queue.requeue(first.id), JobStateError);
  assert.throws(() => queue.requeue('job_9999'), UnknownJobError);
});

```


## File tests/store.test.ts
```
import assert from 'node:assert/strict';
import { appendFileSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { FileStore, ManualClock, Queue, StaleLeaseError, sequentialIds } from '../src/index.ts';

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

test('old logs load as retry-aware records', () => {
  const path = tmp();
  writeFileSync(
    path,
    [
      JSON.stringify({ id: 'job_oldq', type: 'invoice', payload: {}, status: 'queued', enqueuedAt: 1, runAt: 1 }),
      JSON.stringify({
        id: 'job_oldr',
        type: 'invoice',
        payload: {},
        status: 'running',
        enqueuedAt: 1,
        runAt: 1,
        startedAt: 2,
        lease: { token: 'lease_old', workerId: 'w1', expiresAt: 1_000_000 },
      }),
      JSON.stringify({
        id: 'job_oldf',
        type: 'invoice',
        payload: {},
        status: 'failed',
        enqueuedAt: 1,
        runAt: 1,
        startedAt: 2,
        finishedAt: 50,
        error: 'smtp down',
      }),
    ].join('\n') + '\n',
  );

  const queue = new Queue(new FileStore(path), { clock: new ManualClock(100), retry: { maxAttempts: 7 } });
  assert.equal(queue.get('job_oldq').attempts, 0);
  assert.equal(queue.get('job_oldq').maxAttempts, 7);
  assert.equal(queue.get('job_oldr').attempts, 1);
  assert.equal(queue.get('job_oldr').maxAttempts, 7);
  const failed = queue.get('job_oldf');
  assert.equal(failed.status, 'dead');
  assert.equal(failed.deadAt, 50);
  assert.equal(failed.error, 'smtp down');
});

test('an expired lease failure survives a restart', () => {
  const path = tmp();
  const clock = new ManualClock(1_000);
  const q1 = new Queue(new FileStore(path), {
    clock,
    ids: sequentialIds(),
    leaseMs: 1_000,
    retry: { maxAttempts: 1 },
  });
  const job = q1.enqueue('invoice', { n: 1 });
  q1.claim('w1');

  clock.advance(1_000);
  const q2 = new Queue(new FileStore(path), { clock, retry: { maxAttempts: 1 } });
  assert.equal(q2.get(job.id).status, 'dead');
  assert.equal(q2.get(job.id).deadAt, 2_000);

  const q3 = new Queue(new FileStore(path), { clock, retry: { maxAttempts: 1 } });
  assert.equal(q3.get(job.id).status, 'dead');
  assert.deepEqual(q3.deadLetters().map((j) => j.id), [job.id]);
});

test('a stale lease operation changes nothing in the log', () => {
  const path = tmp();
  const clock = new ManualClock(1_000);
  const queue = new Queue(new FileStore(path), { clock, ids: sequentialIds(), leaseMs: 1_000 });
  queue.enqueue('invoice', { n: 1 });
  const lease = queue.claim('w1')!;
  clock.advance(1_000);
  const before = readFileSync(path, 'utf8');

  assert.throws(() => queue.complete(lease, 'late'), StaleLeaseError);
  assert.equal(readFileSync(path, 'utf8'), before);
});

```


## File tests/worker.test.ts
```
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ManualClock, MemoryStore, PermanentError, Queue, Worker, sequentialIds } from '../src/index.ts';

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

test('handlers see the 1-based attempt and transient errors run again', async () => {
  const clock = new ManualClock(0);
  const queue = new Queue(new MemoryStore(), {
    clock,
    ids: sequentialIds(),
    retry: { maxAttempts: 2, baseDelayMs: 500 },
  });
  const attempts: number[] = [];
  const worker = new Worker(queue, {
    invoice: (_p, ctx) => {
      attempts.push(ctx.attempt);
      if (ctx.attempt === 1) throw new Error('smtp down');
      return 'sent';
    },
  });
  const job = queue.enqueue('invoice', { n: 1 });

  const first = await worker.runOnce();
  assert.equal(first?.status, 'queued');
  assert.equal(first?.error, 'smtp down');
  assert.deepEqual(attempts, [1]);
  assert.equal(await worker.runOnce(), null);

  clock.advance(500);
  const second = await worker.runOnce();
  assert.equal(second?.status, 'done');
  assert.equal(second?.result, 'sent');
  assert.deepEqual(attempts, [1, 2]);
  assert.equal(queue.get(job.id).status, 'done');
  assert.equal(queue.get(job.id).error, undefined);
});

test('a permanent handler error moves the job to dead letters', async () => {
  const clock = new ManualClock(0);
  const queue = new Queue(new MemoryStore(), { clock, ids: sequentialIds(), retry: { maxAttempts: 3 } });
  const worker = new Worker(queue, {
    invoice: () => {
      throw new PermanentError('customer deleted');
    },
  });
  const job = queue.enqueue('invoice', { n: 1 });
  const settled = await worker.runOnce();
  assert.equal(settled?.status, 'dead');
  assert.equal(settled?.error, 'customer deleted');
  clock.advance(60_000);
  assert.equal(await worker.drain(), 0);
  assert.deepEqual(queue.deadLetters().map((j) => j.id), [job.id]);
});

```


## Objective checks (run by the organiser)
```json
{"objective": {"score": 1.0, "metrics": {"visible": {"ran": 30, "failed": 0, "ok": true, "failing": []}, "hidden": {"ran": 14, "failed": 0, "ok": true, "failing": []}, "original_tests_kept": true}}, "commands_run": 66, "agent_sandbox_calls": 0, "sandbox_refusals_seen": 0, "git_calls": 0}
```