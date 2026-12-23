<script lang="ts">
  import { connection } from '../lib/connection.svelte';
  import type { Store } from '../lib/store.svelte';
  import Icon from './Icon.svelte';

  const { store }: { store: Store } = $props();
  const login = $derived(store.values.login);
  let address = $state('');

  async function submit(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    await connection.send({ name: 'login', address });
    // it gives access to the account, so it doesn't stay on the screen
    address = '';
  }
</script>

<section class="card">
  <h1>{login.status}</h1>
  <p>{store.text('gui.web.login_steps')}</p>
  <button
    type="button"
    class="button primary"
    onclick={() => login.url !== null && connection.send({ name: 'open_url', url: login.url })}
  >
    {store.text('gui.web.open_login')}
    <Icon name="external" />
  </button>
  <form class="toolbar" onsubmit={submit}>
    <input
      class="field"
      type="password"
      dir="ltr"
      aria-label={store.text('gui.web.login_address')}
      placeholder={store.text('gui.web.login_address')}
      autocomplete="off"
      required
      bind:value={address}
    />
    <button class="button">{store.text('gui.login.button')}</button>
  </form>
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

  p {
    max-width: 60ch;
  }

  input {
    width: 28ch;
  }
</style>
