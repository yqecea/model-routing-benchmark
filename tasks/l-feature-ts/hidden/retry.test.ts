// Hidden checks for the README "Retries and dead letters" spec. Copied next to src/ as hidden_checks/.
import assert from 'node:assert/strict';
import { appendFileSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import * as jq from '../src/index.ts';
import { main } from '../src/cli.ts';

const { FileStore, JobStateError, ManualClock, MemoryStore, Queue, UnknownJobError, Worker, sequentialIds } = jq;
const PermanentError = (jq as any).PermanentError;
const StaleLeaseError = (jq as any).StaleLeaseError;
const T0 = 1_000_000;

function setup(opts: Record<string, unknown> = {}, store: any = new MemoryStore()) {
  const clock = new ManualClock(T0);
  const queue: any = new Queue(store, { clock, ids: sequentialIds(), leaseMs: 5_000, ...opts });
  return { clock, queue };
}
const boom = () => new Error('smtp timeout');

test('exports PermanentError and StaleLeaseError', () => {
  assert.equal(typeof PermanentError, 'function');
  assert.equal(typeof StaleLeaseError, 'function');
  assert.ok(new StaleLeaseError('job_1', 'x') instanceof JobStateError);
});

test('backoff doubles from baseDelayMs and is capped at maxDelayMs', () => {
  const { clock, queue } = setup({ retry: { maxAttempts: 6, baseDelayMs: 1_000, maxDelayMs: 5_000 } });
  const job = queue.enqueue('invoice', {});
  const gaps: number[] = [];
  for (let i = 0; i < 5; i++) {
    const lease = queue.claim('w1');
    assert.ok(lease, `attempt ${i + 1} claimable`);
    const before = clock.now();
    const after = queue.fail(lease, boom());
    assert.equal(after.status, 'queued');
    gaps.push(after.runAt - before);
    assert.equal(queue.claim('w1'), null, 'not claimable before runAt');
    clock.set(after.runAt);
  }
  assert.deepEqual(gaps, [1_000, 2_000, 4_000, 5_000, 5_000]);
  const last = queue.fail(queue.claim('w1'), boom());
  assert.equal(last.status, 'dead');
  assert.equal(queue.get(job.id).attempts, 6);
});

test('default is three attempts in total, first run included', () => {
  const { clock, queue } = setup();
  const job = queue.enqueue('invoice', {});
  let runs = 0;
  for (;;) {
    clock.advance(60_000);
    const lease = queue.claim('w1');
    if (!lease) break;
    runs++;
    queue.fail(lease, boom());
  }
  assert.equal(runs, 3);
  const dead = queue.get(job.id);
  assert.equal(dead.status, 'dead');
  assert.equal(dead.error, 'smtp timeout');
  assert.equal(dead.attempts, 3);
});

test('maxAttempts 1 means no retry; per-job maxAttempts beats the queue default', () => {
  const { clock, queue } = setup({ retry: { maxAttempts: 1 } });
  const once = queue.enqueue('invoice', { n: 1 });
  const twice = queue.enqueue('invoice', { n: 2 }, { maxAttempts: 2 });
  assert.equal(queue.fail(queue.claim('w1'), boom()).status, 'dead');
  assert.equal(queue.get(once.id).status, 'dead');
  assert.equal(queue.fail(queue.claim('w1'), boom()).status, 'queued');
  clock.advance(60_000);
  assert.equal(queue.fail(queue.claim('w1'), boom()).status, 'dead');
  assert.equal(queue.get(twice.id).maxAttempts, 2);
});

test('PermanentError from a handler goes straight to the dead letters', async () => {
  const { queue } = setup();
  const job = queue.enqueue('invoice', { customer: 'gone' });
  const worker = new Worker(queue, { invoice: () => { throw new PermanentError('customer deleted'); } });
  await worker.runOnce();
  const dead = queue.get(job.id);
  assert.equal(dead.status, 'dead');
  assert.equal(dead.attempts, 1);
  assert.equal(dead.error, 'customer deleted');
});

test('worker retries with ctx.attempt counting up', async () => {
  const { clock, queue } = setup();
  const seen: number[] = [];
  const worker = new Worker(queue, {
    invoice: (_p: unknown, ctx: any) => {
      seen.push(ctx.attempt);
      if (ctx.attempt < 3) throw boom();
      return 'sent';
    },
  });
  const job = queue.enqueue('invoice', {});
  for (let i = 0; i < 3; i++) {
    await worker.drain();
    clock.advance(10_000);
  }
  assert.deepEqual(seen, [1, 2, 3]);
  assert.equal(queue.get(job.id).status, 'done');
});

test('an expired lease is a failed attempt, visible without any claim', () => {
  const { clock, queue } = setup();
  const job = queue.enqueue('resize', {});
  const lease = queue.claim('w1');
  clock.advance(5_000 + 300);
  const seen = queue.get(job.id);
  assert.equal(seen.status, 'queued');
  assert.equal(seen.attempts, 1);
  assert.equal(seen.error, 'lease expired');
  assert.equal(seen.runAt, lease.expiresAt + 1_000);
  assert.equal(queue.stats().running, 0);
  assert.equal(queue.claim('w2'), null, 'backoff counts from the expiry');
  clock.set(lease.expiresAt + 1_000);
  assert.equal(queue.claim('w2')?.jobId, job.id);
});

test('expiry on the last attempt is dead at expiresAt and listed', () => {
  const { clock, queue } = setup({ retry: { maxAttempts: 1 } });
  const job = queue.enqueue('resize', {});
  const lease = queue.claim('w1');
  clock.advance(60_000);
  const dead = queue.deadLetters();
  assert.deepEqual(dead.map((j: any) => j.id), [job.id]);
  assert.equal(dead[0].deadAt, lease.expiresAt);
  assert.equal(queue.stats().dead, 1);
  assert.equal('failed' in queue.stats(), false);
});

test('a late worker cannot overwrite the worker that took over', () => {
  const { clock, queue } = setup();
  const job = queue.enqueue('resize', {});
  const slow = queue.claim('slow');
  clock.advance(60_000);
  const fresh = queue.claim('fresh');
  assert.equal(fresh.jobId, job.id);
  assert.throws(() => queue.complete(slow, 'late'), StaleLeaseError);
  assert.throws(() => queue.fail(slow, boom()), StaleLeaseError);
  assert.throws(() => queue.extend(slow, 1_000), StaleLeaseError);
  const now = queue.get(job.id);
  assert.equal(now.status, 'running');
  assert.equal(now.lease.workerId, 'fresh');
  assert.equal(queue.complete(fresh, 'ok').status, 'done');
});

test('an expired lease is stale even when nobody reclaimed the job', () => {
  const { clock, queue } = setup();
  const job = queue.enqueue('resize', {});
  const lease = queue.claim('w1');
  clock.advance(6_000);
  assert.throws(() => queue.complete(lease, 'late'), StaleLeaseError);
  assert.equal(queue.get(job.id).status, 'queued');
});

test('dead letters are ordered by deadAt then id; requeue starts over', () => {
  const { clock, queue } = setup({ retry: { maxAttempts: 1 } });
  const a = queue.enqueue('x', 1);
  const b = queue.enqueue('x', 2);
  const c = queue.enqueue('x', 3);
  const lb = queue.claim('w', undefined);
  const la = queue.claim('w');
  const lc = queue.claim('w');
  queue.fail(lc, boom());
  clock.advance(10);
  queue.fail(la, boom());
  queue.fail(lb, boom());
  assert.deepEqual(queue.deadLetters().map((j: any) => j.payload), [3, 1, 2].map((n) => [a, b, c][n - 1].payload));
  clock.advance(100);
  const back = queue.requeue(b.id);
  assert.equal(back.status, 'queued');
  assert.equal(back.attempts, 0);
  assert.equal(back.runAt, clock.now());
  assert.equal(back.error, undefined);
  assert.equal(back.deadAt, undefined);
  assert.equal(queue.claim('w')?.jobId, b.id);
  assert.throws(() => queue.requeue(b.id), JobStateError);
  assert.throws(() => queue.requeue('job_9999'), UnknownJobError);
});

test('attempts and dead letters survive a restart; retries continue where they stopped', () => {
  const path = join(mkdtempSync(join(tmpdir(), 'jobq-h-')), 'jobs.jsonl');
  const { clock, queue } = setup({ retry: { maxAttempts: 4 } }, new FileStore(path));
  const job = queue.enqueue('invoice', {});
  const gone = queue.enqueue('invoice', {}, { maxAttempts: 1 });
  queue.fail(queue.claim('w'), boom());
  queue.fail(queue.claim('w'), boom());
  clock.advance(1_000);
  queue.fail(queue.claim('w'), boom());
  const q2: any = new Queue(new FileStore(path), { clock, ids: sequentialIds(), leaseMs: 5_000 });
  assert.equal(q2.get(job.id).attempts, 2);
  assert.equal(q2.get(job.id).maxAttempts, 4);
  assert.deepEqual(q2.deadLetters().map((j: any) => j.id), [gone.id]);
  clock.advance(60_000);
  q2.fail(q2.claim('w'), boom());
  clock.advance(60_000);
  q2.fail(q2.claim('w'), boom());
  assert.equal(q2.get(job.id).status, 'dead', 'fourth attempt was the last, the default 3 does not apply');
});

test('logs written before retries still load', () => {
  const path = join(mkdtempSync(join(tmpdir(), 'jobq-old-')), 'jobs.jsonl');
  const old = [
    { id: 'job_0001', type: 'invoice', payload: {}, status: 'failed', enqueuedAt: 10, runAt: 10, startedAt: 20, finishedAt: 30, error: 'smtp' },
    { id: 'job_0002', type: 'invoice', payload: {}, status: 'queued', enqueuedAt: 40, runAt: 40 },
    { id: 'job_0003', type: 'invoice', payload: {}, status: 'running', enqueuedAt: 50, runAt: 50, startedAt: 60,
      lease: { token: 'lease_0001', workerId: 'w', expiresAt: 100 } },
  ];
  appendFileSync(path, old.map((r) => JSON.stringify(r)).join('\n') + '\n');
  const clock = new ManualClock(T0);
  const q: any = new Queue(new FileStore(path), { clock, ids: sequentialIds(), retry: { maxAttempts: 2 } });
  const dead = q.get('job_0001');
  assert.equal(dead.status, 'dead');
  assert.equal(dead.deadAt, 30);
  assert.equal(q.get('job_0002').attempts, 0);
  const crashed = q.get('job_0003');
  assert.equal(crashed.status, 'queued');
  assert.equal(crashed.attempts, 1);
  assert.equal(crashed.error, 'lease expired');
  assert.deepEqual(q.deadLetters().map((j: any) => j.id), ['job_0001']);
  const l2 = q.claim('w');
  assert.equal(l2.jobId, 'job_0002');
  q.fail(l2, boom());
  assert.equal(q.get('job_0002').status, 'queued');
  q.fail(q.claim('w'), boom());
  assert.equal(q.get('job_0003').status, 'dead', 'two attempts with the queue default of 2');
});

test('cli: dead, requeue and stats', () => {
  const data = join(mkdtempSync(join(tmpdir(), 'jobq-cli-h-')), 'jobs.jsonl');
  appendFileSync(data, JSON.stringify({ id: 'job_0007', type: 'invoice', payload: {}, status: 'failed', enqueuedAt: 1, runAt: 1, finishedAt: 5, error: 'mail bounced' }) + '\n');
  const out: string[] = [];
  const run = (...a: string[]) => { out.length = 0; return main(a, (s) => out.push(s), () => {}); };
  assert.equal(run('--data', data, '--now', '1000', 'stats'), 0);
  assert.match(out.join('\n'), /dead=1/);
  assert.doesNotMatch(out.join('\n'), /failed=/);
  assert.equal(run('--data', data, '--now', '1000', 'dead'), 0);
  assert.match(out.join('\n'), /job_0007.*invoice[\s\S]*mail bounced/);
  assert.equal(run('--data', data, '--now', '1000', 'requeue', 'job_0007'), 0);
  assert.equal(run('--data', data, '--now', '1000', 'list', '--status', 'queued'), 0);
  assert.match(out.join('\n'), /job_0007/);
  assert.notEqual(run('--data', data, '--now', '1000', 'requeue', 'job_0007'), 0);
});
