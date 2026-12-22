import { expect, it } from 'vitest';
import type { CurrentDrop } from './protocol';
import { formatDuration, remainingSeconds, secondsLeft } from './time';

it('counts down only while the drop is being mined', () => {
  const drop = { seconds: 60, counting: true } as CurrentDrop;
  expect(secondsLeft(drop, 0)).toBe(60);
  expect(secondsLeft(drop, 1999)).toBe(59);
  expect(secondsLeft(drop, 90_000)).toBe(0);
  expect(secondsLeft({ ...drop, counting: false }, 5000)).toBe(60);
});

// the same cases as in tests/test_countdown.py
it.each([
  [5, 60, 300],
  [5, 59, 299],
  [5, 0, 240],
  [0, 60, 0],
  [0, 0, 0],
])('%i minutes with %i seconds are %i seconds', (minutes, seconds, expected) => {
  expect(remainingSeconds(minutes, seconds)).toBe(expected);
});

it('formats durations', () => {
  expect(formatDuration(0)).toBe('0:00:00');
  expect(formatDuration(36_061)).toBe('10:01:01');
});
