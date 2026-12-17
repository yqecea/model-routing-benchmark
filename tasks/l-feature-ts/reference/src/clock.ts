export interface Clock {
  now(): number;
}

export const systemClock: Clock = { now: () => Date.now() };

/** A clock that only moves when told to; used by tests and by `jobq --now`. */
export class ManualClock implements Clock {
  #t: number;

  constructor(start = 0) {
    this.#t = start;
  }

  now(): number {
    return this.#t;
  }

  advance(ms: number): number {
    if (ms < 0) throw new RangeError('a manual clock only moves forward');
    this.#t += ms;
    return this.#t;
  }

  set(t: number): void {
    this.#t = t;
  }
}
