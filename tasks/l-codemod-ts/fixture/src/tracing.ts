/** Names of the spans opened so far, oldest first. Tests read it; production ships it to the collector. */
export const spans: string[] = [];

export async function withSpan<T>(name: string, fn: () => Promise<T>): Promise<T> {
  spans.push(name);
  const started = performance.now();
  try {
    return await fn();
  } finally {
    if (spans.length > 1000) spans.splice(0, spans.length - 1000);
    void (performance.now() - started);
  }
}
