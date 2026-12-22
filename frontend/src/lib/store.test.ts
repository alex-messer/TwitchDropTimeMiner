import { expect, it } from 'vitest';
import type { Channel, FullState } from './protocol';
import { Store } from './store.svelte';

const channel = (id: string, name = id): Channel => ({ id, name }) as Channel;

function makeStore(): Store {
  return new Store({
    texts: { gui: { a: '✔ Status: ⏳', b: '{x} of {y}' } },
    channels: [channel('1'), channel('2')],
    campaigns: [],
    followers: [],
    websockets: [],
    log: [],
    status: '',
  } as unknown as FullState);
}

const names = (store: Store): string[] => [...store.items.channels.values()].map((c) => c.name);

it('applies updates in order and keeps the position of changed items', () => {
  const store = makeStore();
  store.apply({
    kind: 'updates',
    updates: [
      { kind: 'put', section: 'channels', value: channel('1', 'changed') },
      { kind: 'put', section: 'channels', value: channel('3') },
      { kind: 'remove', section: 'channels', id: '2' },
      { kind: 'set', section: 'status', value: 'new' },
    ],
  });
  expect(names(store)).toEqual(['changed', '3']);
  expect(store.values.status).toBe('new');
  store.apply({ kind: 'updates', updates: [{ kind: 'clear', section: 'channels' }] });
  expect(names(store)).toEqual([]);
});

it('limits the log', () => {
  const store = makeStore();
  for (let id = 0; id < 510; id += 1) {
    const value = { id: String(id), time: 0, text: '' };
    store.apply({ kind: 'updates', updates: [{ kind: 'put', section: 'log', value }] });
  }
  expect(store.items.log.size).toBe(500);
  expect(store.items.log.has('9')).toBe(false);
});

it('returns texts', () => {
  const store = makeStore();
  expect(store.label('gui.a')).toBe('Status');
  expect(store.text('gui.b', { x: 0 })).toBe('0 of {y}');
  expect(store.text('gui.missing.path')).toBe('gui.missing.path');
});
