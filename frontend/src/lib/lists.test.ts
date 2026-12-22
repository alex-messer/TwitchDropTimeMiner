import { expect, it } from 'vitest';
import { moved, sortedBy } from './lists';

it('moves items', () => {
  expect(moved(['a', 'b', 'c'], 0, 2)).toEqual(['b', 'c', 'a']);
  expect(moved(['a', 'b', 'c'], 2, 0)).toEqual(['c', 'a', 'b']);
});

it('sorts texts up, numbers down and unknown values last', () => {
  const sorted = <T extends string | number | null>(keys: T[]): T[] => sortedBy(keys, (key) => key);
  expect(sorted(['b', '', 'A', 'c'])).toEqual(['A', 'b', 'c', '']);
  expect(sorted([5, null, 100, -3])).toEqual([100, 5, -3, null]);
});

it('keeps the order of equal items, and the original list', () => {
  const items = [
    { id: 1, key: 'x' },
    { id: 2, key: 'a' },
    { id: 3, key: 'x' },
  ];
  expect(sortedBy(items, ({ key }) => key).map(({ id }) => id)).toEqual([2, 1, 3]);
  expect(items.map(({ id }) => id)).toEqual([1, 2, 3]);
});
