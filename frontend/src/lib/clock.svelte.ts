import { createSubscriber } from 'svelte/reactivity';

/** The current time, which updates the parts of the page that use it. */
class Clock {
  readonly #subscribe: () => void;

  constructor(interval: number) {
    this.#subscribe = createSubscriber((update) => {
      const timer = setInterval(update, interval);
      return () => clearInterval(timer);
    });
  }

  /** Milliseconds since 1970. */
  get now(): number {
    this.#subscribe();
    return Date.now();
  }

  /** Milliseconds since the page was opened, not affected by changes of the system time. */
  get monotonic(): number {
    this.#subscribe();
    return performance.now();
  }
}

export const secondClock = new Clock(1000);
export const minuteClock = new Clock(60_000);
