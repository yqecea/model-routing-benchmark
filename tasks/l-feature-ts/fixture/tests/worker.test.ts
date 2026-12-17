import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ManualClock, MemoryStore, Queue, Worker, sequentialIds } from '../src/index.ts';

test('drain runs every due job with its handler', async () => {
  const clock = new ManualClock(0);
  const queue = new Queue(new MemoryStore(), { clock, ids: sequentialIds() });
  const seen: unknown[] = [];
  const worker = new Worker(queue, {
    resize: async (p) => {
      seen.push(p);
      return { ok: true };
    },
  });
  queue.enqueue('resize', { w: 1 });
  queue.enqueue('resize', { w: 2 });
  queue.enqueue('resize', { w: 3 }, { delayMs: 500 });
  queue.enqueue('invoice', { n: 1 });
  assert.equal(await worker.drain(), 2);
  assert.deepEqual(seen, [{ w: 1 }, { w: 2 }]);
  clock.advance(500);
  assert.equal(await worker.drain(), 1);
  assert.equal(queue.list({ type: 'invoice' })[0].status, 'queued');
});

test('a handler can extend its lease', async () => {
  const clock = new ManualClock(0);
  const queue = new Queue(new MemoryStore(), { clock, ids: sequentialIds(), leaseMs: 1_000 });
  const worker = new Worker(queue, {
    slow: (_p, ctx) => {
      clock.advance(900);
      ctx.extend(5_000);
      clock.advance(2_000);
      return 'ok';
    },
  });
  const job = queue.enqueue('slow', null);
  await worker.runOnce();
  assert.equal(queue.get(job.id).status, 'done');
});
