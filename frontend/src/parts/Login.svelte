<script lang="ts">
  import { connection } from '../lib/connection.svelte';
  import type { Store } from '../lib/store.svelte';
  import Icon from './Icon.svelte';

  const { store }: { store: Store } = $props();
  const login = $derived(store.values.login);
</script>

<section class="card">
  <h1>{login.status}</h1>
  <p>{store.text('gui.web.enter_code')}</p>
  <p class="code" dir="ltr">{login.code}</p>
  <button
    type="button"
    class="button primary"
    onclick={() => login.url !== null && connection.send({ name: 'open_url', url: login.url })}
  >
    {store.text('gui.web.open_activation')}
    <Icon name="external" />
  </button>
</section>

<style>
  section {
    display: grid;
    justify-items: center;
    gap: var(--space-3);
    margin-bottom: var(--space-3);
    padding: var(--space-6) var(--space-3);
    border-color: var(--color-border-input-focus);
    text-align: center;
  }

  .code {
    font-size: var(--font-size-1);
    font-weight: var(--font-weight-semibold);
    letter-spacing: 0.16em;
    user-select: all;
  }
</style>
