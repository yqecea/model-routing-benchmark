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
