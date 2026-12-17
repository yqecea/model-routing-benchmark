export type JobStatus = 'queued' | 'running' | 'done' | 'failed';

export const JOB_STATUSES: readonly JobStatus[] = ['queued', 'running', 'done', 'failed'];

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
  dedupeKey?: string;
  lease?: LeaseInfo;
  startedAt?: number;
  finishedAt?: number;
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
}

export interface ListFilter {
  status?: JobStatus;
  type?: string;
}

export type Stats = Record<JobStatus, number>;
