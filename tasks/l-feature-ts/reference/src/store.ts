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
  const job = r as unknown as JobRecord & { status: string };
  if (job.attempts === undefined) job.attempts = job.status === 'running' ? 1 : 0;
  if (job.status === 'failed') return { ...job, status: 'dead', deadAt: job.finishedAt ?? job.runAt };
  return job;
}
