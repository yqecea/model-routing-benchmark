import type { JobRecord, Stats } from './types.ts';

function iso(t: number | undefined): string {
  return t === undefined ? '-' : new Date(t).toISOString().replace('.000Z', 'Z');
}

function clip(text: string, width: number): string {
  return text.length <= width ? text : text.slice(0, width - 1) + '…';
}

export function jobTable(jobs: readonly JobRecord[]): string {
  const rows = [['ID', 'TYPE', 'STATUS', 'RUN AT', 'NOTE']];
  for (const j of jobs) rows.push([j.id, j.type, j.status, iso(j.runAt), clip(j.error ?? '', 40)]);
  const widths = rows[0].map((_, c) => Math.max(...rows.map((r) => r[c].length)));
  return rows.map((r) => r.map((cell, c) => cell.padEnd(widths[c])).join('  ').trimEnd()).join('\n');
}

export function deadTable(jobs: readonly JobRecord[]): string {
  const rows = [['ID', 'TYPE', 'ATTEMPTS', 'DIED', 'ERROR']];
  for (const j of jobs) rows.push([j.id, j.type, String(j.attempts), iso(j.deadAt), clip(j.error ?? '', 60)]);
  const widths = rows[0].map((_, c) => Math.max(...rows.map((r) => r[c].length)));
  return rows.map((r) => r.map((cell, c) => cell.padEnd(widths[c])).join('  ').trimEnd()).join('\n');
}

export function statsLine(s: Stats): string {
  return Object.entries(s)
    .map(([k, v]) => `${k}=${v}`)
    .join(' ');
}

export function jobDetail(j: JobRecord): string {
  const lines = [
    `id:        ${j.id}`,
    `type:      ${j.type}`,
    `status:    ${j.status}`,
    `enqueued:  ${iso(j.enqueuedAt)}`,
    `run at:    ${iso(j.runAt)}`,
    `attempts:  ${j.attempts}${j.maxAttempts === undefined ? '' : ` of ${j.maxAttempts}`}`,
  ];
  if (j.dedupeKey) lines.push(`key:       ${j.dedupeKey}`);
  if (j.lease) lines.push(`lease:     ${j.lease.workerId} until ${iso(j.lease.expiresAt)}`);
  if (j.deadAt !== undefined) lines.push(`dead:      ${iso(j.deadAt)}`);
  if (j.finishedAt !== undefined) lines.push(`finished:  ${iso(j.finishedAt)}`);
  if (j.error) lines.push(`error:     ${j.error}`);
  lines.push(`payload:   ${JSON.stringify(j.payload)}`);
  return lines.join('\n');
}
