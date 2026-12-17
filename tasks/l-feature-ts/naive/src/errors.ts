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

/** The lease expired, or its job was claimed again or finished: the holder no longer owns the job. */
export class StaleLeaseError extends JobStateError {
  constructor(jobId: string, message: string) {
    super(jobId, message);
    this.name = 'StaleLeaseError';
  }
}

/** Thrown by a handler when retrying cannot help; the job goes straight to the dead letters. */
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
