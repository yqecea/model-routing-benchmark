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
  type RetryPolicy,
  type Stats,
} from './types.ts';

export interface QueueOptions {
  clock?: Clock;
  ids?: IdSource;
  /** How long a claim is valid. A worker that has not finished by then loses the job and the attempt. */
  leaseMs?: number;
  retry?: Partial<RetryPolicy>;
}

const DEFAULT_RETRY: RetryPolicy = { maxAttempts: 3, baseDelayMs: 1_000, maxDelayMs: 60_000 };

function checkAttempts(n: number): number {
  if (!Number.isInteger(n) || n < 1) throw new RangeError('maxAttempts must be a whole number of at least 1');
  return n;
}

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
    this.retry = { ...DEFAULT_RETRY, ...opts.retry };
    if (!(this.leaseMs > 0)) throw new RangeError('leaseMs must be positive');
    checkAttempts(this.retry.maxAttempts);
  }

  /** Delay before the retry that follows failed attempt n (1-based). */
  backoff(n: number): number {
    return Math.min(this.retry.maxDelayMs, this.retry.baseDelayMs * 2 ** (n - 1));
  }

  enqueue(type: string, payload: unknown, opts: EnqueueOptions = {}): JobRecord {
    if (!type) throw new TypeError('job type must be a non-empty string');
    if (opts.runAt !== undefined && opts.delayMs !== undefined) throw new TypeError('give runAt or delayMs, not both');
    if (opts.dedupeKey !== undefined) {
      const twin = this.#all().find((j) => j.dedupeKey === opts.dedupeKey && (j.status === 'queued' || j.status === 'running'));
      if (twin) return twin;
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
      maxAttempts: checkAttempts(opts.maxAttempts ?? this.retry.maxAttempts),
      ...(opts.dedupeKey !== undefined && { dedupeKey: opts.dedupeKey }),
    };
    this.store.put(job);
    return job;
  }

  /** The next due job of one of `types` (any type when omitted), oldest runAt first, or null. */
  claim(workerId: string, types?: readonly string[]): Lease | null {
    const now = this.clock.now();
    const job = this.#all()
      .filter((j) => j.status === 'queued' && j.runAt <= now && (!types || types.includes(j.type)))
      .sort((a, b) => a.runAt - b.runAt || a.enqueuedAt - b.enqueuedAt || a.id.localeCompare(b.id))[0];
    if (!job) return null;
    const lease = { token: this.#ids.next('lease'), workerId, expiresAt: now + this.leaseMs };
    const claimed: JobRecord = { ...job, status: 'running', lease, startedAt: now, attempts: job.attempts + 1 };
    this.store.put(claimed);
    return { jobId: job.id, ...lease, job: claimed };
  }

  complete(lease: Lease, result?: unknown): JobRecord {
    const { lease: _, ...job } = this.#owned(lease);
    const done: JobRecord = { ...job, status: 'done', finishedAt: this.clock.now(), result };
    this.store.put(done);
    return done;
  }

  fail(lease: Lease, error: unknown): JobRecord {
    const next = this.#afterFailure(this.#owned(lease), errorMessage(error), this.clock.now(), error instanceof PermanentError);
    this.store.put(next);
    return next;
  }

  /** Push a running job's lease out, for handlers that know they need longer. */
  extend(lease: Lease, ms = this.leaseMs): Lease {
    const job = this.#owned(lease);
    const expiresAt = this.clock.now() + ms;
    const next = { ...job, lease: { ...job.lease!, expiresAt } };
    this.store.put(next);
    return { ...lease, expiresAt, job: next };
  }

  get(id: string): JobRecord {
    const job = this.store.get(id);
    if (!job) throw new UnknownJobError(id);
    return this.#settle(job);
  }

  list(filter: ListFilter = {}): JobRecord[] {
    return this.#all()
      .filter((j) => (!filter.status || j.status === filter.status) && (!filter.type || j.type === filter.type))
      .sort((a, b) => a.enqueuedAt - b.enqueuedAt || a.id.localeCompare(b.id));
  }

  stats(): Stats {
    const out = Object.fromEntries(JOB_STATUSES.map((s) => [s, 0])) as Stats;
    for (const j of this.#all()) out[j.status]++;
    return out;
  }

  deadLetters(): JobRecord[] {
    return this.#all()
      .filter((j) => j.status === 'dead')
      .sort((a, b) => a.deadAt! - b.deadAt! || a.id.localeCompare(b.id));
  }

  requeue(id: string): JobRecord {
    const job = this.get(id);
    if (job.status !== 'dead') throw new JobStateError(id, `is ${job.status}, only dead jobs can be requeued`);
    const { deadAt: _d, error: _e, finishedAt: _f, ...rest } = job;
    const next: JobRecord = { ...rest, status: 'queued', attempts: 0, runAt: this.clock.now() };
    this.store.put(next);
    return next;
  }

  #all(): JobRecord[] {
    return this.store.all().map((j) => this.#settle(j));
  }

  /** A running job whose lease ran out failed its attempt at the moment the lease expired. */
  #settle(job: JobRecord): JobRecord {
    if (job.status !== 'running' || !job.lease || job.lease.expiresAt > this.clock.now()) return job;
    const next = this.#afterFailure(job, 'lease expired', job.lease.expiresAt, false);
    this.store.put(next);
    return next;
  }

  #afterFailure(job: JobRecord, error: string, at: number, permanent: boolean): JobRecord {
    const { lease: _, ...rest } = job;
    if (permanent || job.attempts >= (job.maxAttempts ?? this.retry.maxAttempts)) {
      return { ...rest, status: 'dead', deadAt: at, finishedAt: at, error };
    }
    return { ...rest, status: 'queued', runAt: at + this.backoff(job.attempts), error };
  }

  /** The job, if `lease` is still the job's current lease. */
  #owned(lease: Lease): JobRecord {
    const job = this.get(lease.jobId);
    if (job.status !== 'running' || job.lease?.token !== lease.token) {
      throw new StaleLeaseError(job.id, `lease ${lease.token} is no longer current (job is ${job.status})`);
    }
    return job;
  }
}
