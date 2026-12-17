import type { Queue } from './queue.ts';
import type { JobRecord, Lease } from './types.ts';

export interface JobContext {
  jobId: string;
  /** 1 on the first run, 2 on the first retry, ... */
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
    try {
      const result = await handler(lease.job.payload, ctx);
      settled = this.queue.complete(lease, result);
    } catch (err) {
      settled = this.queue.fail(lease, err);
    }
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
