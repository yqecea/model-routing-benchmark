import assert from 'node:assert/strict';
import { appendFileSync, mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { FileStore, ManualClock, Queue, sequentialIds } from '../src/index.ts';

const tmp = () => join(mkdtempSync(join(tmpdir(), 'jobq-')), 'jobs.jsonl');

test('state survives a restart', () => {
  const path = tmp();
  const clock = new ManualClock(50_000);
  const q1 = new Queue(new FileStore(path), { clock, ids: sequentialIds() });
  const a = q1.enqueue('invoice', { n: 1 });
  q1.enqueue('invoice', { n: 2 }, { delayMs: 1_000 });
  q1.complete(q1.claim('w1')!, { ok: true });
  const q2 = new Queue(new FileStore(path), { clock });
  assert.equal(q2.get(a.id).status, 'done');
  assert.deepEqual(q2.list({ status: 'queued' }).map((j) => j.payload), [{ n: 2 }]);
});

test('a torn last line is ignored', () => {
  const path = tmp();
  const q = new Queue(new FileStore(path), { clock: new ManualClock(1), ids: sequentialIds() });
  q.enqueue('invoice', {});
  appendFileSync(path, '{"id":"job_0002","type":"inv');
  assert.equal(new FileStore(path).all().length, 1);
});

test('compact keeps one line per job', () => {
  const path = tmp();
  const store = new FileStore(path);
  const q = new Queue(store, { clock: new ManualClock(1), ids: sequentialIds() });
  q.enqueue('a', {});
  q.complete(q.claim('w')!, null);
  assert.equal(store.garbage, 2);
  store.compact();
  assert.equal(readFileSync(path, 'utf8').trim().split('\n').length, 1);
  assert.equal(new FileStore(path).all()[0].status, 'done');
});

test('a broken line in the middle is an error', () => {
  const path = tmp();
  appendFileSync(path, 'nope\n{"id":"job_1","type":"a","status":"queued","enqueuedAt":1,"runAt":1}\n');
  assert.throws(() => new FileStore(path), /jobs.jsonl:1/);
});
