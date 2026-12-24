/** Returns how many columns of at least this width fit next to each other. */
export function columnCount(width: number, minimum: number, gap: number): number {
  return Math.max(1, Math.floor((width + gap) / (minimum + gap)));
}

/** Distributes the items, each of them to the column that is the shortest one so far. */
export function masonry<T>(
  items: readonly T[],
  columns: number,
  getHeight: (item: T) => number,
): T[][] {
  const result = Array.from({ length: columns }, () => ({ items: [] as T[], height: 0 }));
  for (const item of items) {
    const shortest = result.reduce((a, b) => (b.height < a.height ? b : a));
    shortest.items.push(item);
    shortest.height += getHeight(item);
  }
  return result.map((column) => column.items);
}
