/** Returns a copy of the list with one of the items moved to another position. */
export function moved<T>(items: readonly T[], from: number, to: number): T[] {
  const result = [...items];
  result.splice(to, 0, ...result.splice(from, 1));
  return result;
}

/** Returns a sorted copy: texts from A to Z, numbers from the highest, unknown values last. */
export function sortedBy<T>(items: readonly T[], getKey: (item: T) => string | number | null): T[] {
  const compare = (a: string | number | null, b: string | number | null): number => {
    if (typeof a === 'number' && typeof b === 'number') return b - a;
    return String(a).localeCompare(String(b));
  };
  const isUnknown = (item: T): boolean => getKey(item) === null || getKey(item) === '';
  return [...items].sort(
    (a, b) => Number(isUnknown(a)) - Number(isUnknown(b)) || compare(getKey(a), getKey(b)),
  );
}
