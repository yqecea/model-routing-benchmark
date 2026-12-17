import { systemClock, type Clock } from './clock.ts';
import { JobStateError, UnknownJobError, errorMessage } from './errors.ts';
import { randomIds, type IdSource } from './ids.ts';
import type { JobStore } from './store.ts';
import { JOB_STATUSES, type EnqueueOptions, type JobRecord, type Lease, type ListFilter, type Stats } from './types.ts';

export interface QueueOptions {
  clock?: Clock;
  ids?: IdSource;
  /** How long a claim is valid. A worker that has not finished by then loses the job to the next claim. */
  leaseMs?: number;
}

export class Queue {
  readonly store: JobStore;
  readonly clock: Clock;
  readonly leaseMs: number;
  #ids: IdSource;

  constructor(store: JobStore, opts: QueueOptions = {}) {
    this.store = store;
    this.clock = opts.clock ?? systemClock;
    this.#ids = opts.ids ?? randomIds;
    this.leaseMs = opts.leaseMs ?? 30_000;
    if (!(this.leaseMs > 0)) throw new RangeError('leaseMs must be positive');
  }

  enqueue(type: string, payload: unknown, opts: EnqueueOptions = {}): JobRecord {
    if (!type) throw new TypeError('job type must be a non-empty string');
    if (opts.runAt !== undefined && opts.delayMs !== undefined) throw new TypeError('give runAt or delayMs, not both');
    if (opts.dedupeKey !== undefined) {
      const twin = this.store.all().find((j) => j.dedupeKey === opts.dedupeKey && (j.status === 'queued' || j.status === 'running'));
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
      .filter((j) => !types || types.includes(j.type))
      .filter((j) => (j.status === 'queued' && j.runAt <= now) || (j.status === 'running' && j.lease !== undefined && j.lease.expiresAt <= now))
      .sort((a, b) => a.runAt - b.runAt || a.enqueuedAt - b.enqueuedAt || a.id.localeCompare(b.id));
    const job = ready[0];
    if (!job) return null;
    const lease = { token: this.#ids.next('lease'), workerId, expiresAt: now + this.leaseMs };
    const claimed: JobRecord = { ...job, status: 'running', lease, startedAt: now };
    this.store.put(claimed);
    return { jobId: job.id, ...lease, job: claimed };
  }

  complete(lease: Lease, result?: unknown): JobRecord {
    const job = this.#running(lease);
    const done: JobRecord = { ...job, status: 'done', finishedAt: this.clock.now(), result, lease: undefined };
    this.store.put(done);
    return done;
  }

  fail(lease: Lease, error: unknown): JobRecord {
    const job = this.#running(lease);
    const failed: JobRecord = { ...job, status: 'failed', finishedAt: this.clock.now(), error: errorMessage(error), lease: undefined };
    this.store.put(failed);
    return failed;
  }

  /** Push a running job's lease out, for handlers that know they need longer. */
  extend(lease: Lease, ms = this.leaseMs): Lease {
    const job = this.#running(lease);
    const expiresAt = this.clock.now() + ms;
    const next = { ...job, lease: { ...job.lease!, expiresAt } };
    this.store.put(next);
    return { ...lease, expiresAt, job: next };
  }

  get(id: string): JobRecord {
    const job = this.store.get(id);
    if (!job) throw new UnknownJobError(id);
    return job;
  }

  list(filter: ListFilter = {}): JobRecord[] {
    return this.store
      .all()
      .filter((j) => (!filter.status || j.status === filter.status) && (!filter.type || j.type === filter.type))
      .sort((a, b) => a.enqueuedAt - b.enqueuedAt || a.id.localeCompare(b.id));
  }

  stats(): Stats {
    const out = Object.fromEntries(JOB_STATUSES.map((s) => [s, 0])) as Stats;
    for (const j of this.store.all()) out[j.status]++;
    return out;
  }

  #running(lease: Lease): JobRecord {
    const job = this.get(lease.jobId);
    if (job.status !== 'running') throw new JobStateError(job.id, `is ${job.status}, not running`);
    return job;
  }
}
