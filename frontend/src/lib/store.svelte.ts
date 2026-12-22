import { SvelteMap } from 'svelte/reactivity';
import type { Collections, FullState, Message, Texts, Update, Values } from './protocol';

type CollectionMaps = { [Name in keyof Collections]: SvelteMap<string, Collections[Name]> };

function indexed<T extends { id: string }>(items: T[]): SvelteMap<string, T> {
  return new SvelteMap(items.map((item) => [item.id, item]));
}

/** The state of the application, as sent by the server. */
export class Store {
  values: Values = $state.raw({} as Values);
  // these stay the same for most of the changes, so what depends on them isn't updated either
  settings = $derived(this.values.settings);
  texts = $derived(this.values.texts);
  /** When the current drop has arrived, which its countdown is based on. */
  dropTime = $state.raw(0);
  items: CollectionMaps = $state.raw({
    channels: new SvelteMap(),
    campaigns: new SvelteMap(),
    followers: new SvelteMap(),
    websockets: new SvelteMap(),
    log: new SvelteMap(),
  });

  constructor(state: FullState) {
    this.#load(state);
  }

  apply(message: Message): void {
    if (message.kind === 'state') this.#load(message.state);
    else for (const update of message.updates) this.#update(update);
  }

  #load(state: FullState): void {
    const { channels, campaigns, followers, websockets, log, ...values } = state;
    this.values = values;
    this.items = {
      channels: indexed(channels),
      campaigns: indexed(campaigns),
      followers: indexed(followers),
      websockets: indexed(websockets),
      log: indexed(log),
    };
    this.dropTime = performance.now();
  }

  #update(update: Update): void {
    if (update.kind === 'set') {
      this.values = { ...this.values, [update.section]: update.value };
      if (update.section === 'drop') this.dropTime = performance.now();
      return;
    }
    // the section decides which type the items have, and both come from the same message
    const items = this.items[update.section] as SvelteMap<string, { id: string }>;
    if (update.kind === 'put') items.set(update.value.id, update.value);
    else if (update.kind === 'remove') items.delete(update.id);
    else items.clear();
    if (update.section === 'log') this.#trimLog();
  }

  #trimLog(): void {
    const { log } = this.items;
    for (const id of log.keys()) {
      if (log.size <= LOG_LINES) break;
      log.delete(id);
    }
  }

  /** Returns a text of the current translation, e.g. text('gui.tabs.help'). */
  text(path: string, values: Record<string, string | number> = {}): string {
    let node: string | Texts | undefined = this.texts;
    for (const key of path.split('.')) {
      node = typeof node === 'object' ? node[key] : undefined;
    }
    if (typeof node !== 'string') return path;
    return node.replace(/\{(\w+)\}/g, (match, key: string) => String(values[key] ?? match));
  }

  /** Same as text, without the decoration that the texts of the old interface come with. */
  label(path: string): string {
    return this.text(path).replace(/^[\s✔❌⏳]+|[\s:：✔❌⏳]+$/gu, '');
  }
}

// the same limit as in web_state.py
const LOG_LINES = 500;
