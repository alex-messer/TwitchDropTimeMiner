import { expect, it } from 'vitest';
import { columnCount, masonry } from './masonry';

const layout = (heights: number[], columns: number): number[][] =>
  masonry(heights, columns, (height) => height);

it('fills the shortest column first, from left to right', () => {
  expect(layout([1, 1, 1, 1, 1], 3)).toEqual([[1, 1], [1, 1], [1]]);
  expect(layout([5, 1, 2, 3, 1], 3)).toEqual([[5], [1, 3], [2, 1]]);
});

it('keeps the order in a single column', () => {
  expect(layout([3, 1, 2], 1)).toEqual([[3, 1, 2]]);
});

it('has empty columns if there are not enough items', () => {
  expect(layout([1], 3)).toEqual([[1], [], []]);
  expect(layout([], 2)).toEqual([[], []]);
});

it('has as many columns as fit, but at least one', () => {
  expect(columnCount(0, 400, 20)).toBe(1);
  expect(columnCount(819, 400, 20)).toBe(1);
  expect(columnCount(820, 400, 20)).toBe(2);
  expect(columnCount(1240, 400, 20)).toBe(3);
});
