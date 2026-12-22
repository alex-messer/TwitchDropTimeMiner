<script lang="ts">
  import { connection } from '../lib/connection.svelte';
  import type { BooleanSetting } from '../lib/protocol';
  import type { Store } from '../lib/store.svelte';

  const { store, name, label }: { store: Store; name: BooleanSetting; label: string } = $props();
  const checked = $derived(store.settings[name]);

  async function change(event: Event & { currentTarget: HTMLInputElement }): Promise<void> {
    const input = event.currentTarget;
    const done = await connection.send({ name: 'set_setting', key: name, value: input.checked });
    // the store didn't change, so it can't put the switch back on its own
    if (!done) input.checked = store.settings[name];
  }
</script>

<label>
  <span>{store.label(label)}</span>
  <input type="checkbox" role="switch" {checked} onchange={change} />
</label>

<style>
  label {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    min-height: 44px;
    cursor: pointer;
  }

  input {
    position: relative;
    flex: none;
    width: 42px;
    height: 24px;
    margin: 0;
    border: 1px solid var(--control-line);
    border-radius: 12px;
    background: var(--bg);
    appearance: none;
    cursor: pointer;
  }

  input::after {
    position: absolute;
    inset-block-start: 3px;
    inset-inline-start: 3px;
    width: 16px;
    height: 16px;
    border-radius: 50%;
    background: var(--muted);
    content: '';
  }

  input:checked {
    border-color: var(--accent);
    background: var(--accent);
  }

  input:checked::after {
    inset-inline-start: 21px;
    background: var(--on-accent);
  }
</style>
