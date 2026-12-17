import assert from 'node:assert/strict';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { main } from '../src/cli.ts';

function cli(...args: string[]) {
  const out: string[] = [];
  const err: string[] = [];
  const code = main(args, (s) => out.push(s), (s) => err.push(s));
  return { code, out: out.join('\n'), err: err.join('\n') };
}

test('enqueue, list, show, stats', () => {
  const data = join(mkdtempSync(join(tmpdir(), 'jobq-cli-')), 'jobs.jsonl');
  const { code, out: id } = cli('--data', data, '--now', '1000', 'enqueue', 'invoice', '{"n":4}', '--key', 'inv-4');
  assert.equal(code, 0);
  assert.match(cli('--data', data, 'list').out, new RegExp(`${id}\\s+invoice\\s+queued`));
  assert.match(cli('--data', data, 'show', id).out, /payload:\s+\{"n":4\}/);
  assert.match(cli('--data', data, 'stats').out, /queued=1/);
  assert.equal(cli('--data', data, 'show', 'job_nope').code, 1);
  assert.equal(cli('--data', data, 'frobnicate').code, 2);
});
