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
      case 'dead':
        out(deadTable(queue.deadLetters()));
        return 0;
      case 'requeue': {
        if (!rest[0]) throw new UsageError('requeue needs a job id');
        out(queue.requeue(rest[0]).id);
        return 0;
      }
      case 'stats':
        out(statsLine(queue.stats()));
        return 0;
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
