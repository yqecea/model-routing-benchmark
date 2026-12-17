import assert from 'node:assert/strict';
import { test } from 'node:test';
import { JobStateError, ManualClock, MemoryStore, Queue, UnknownJobError, sequentialIds } from '../src/index.ts';

function setup(leaseMs = 5_000) {
  const clock = new ManualClock(1_000_000);
  const queue = new Queue(new MemoryStore(), { clock, ids: sequentialIds(), leaseMs });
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
  assert.throws(() => queue.complete(lease, null), JobStateError);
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
