<script lang="ts">
  import { connection } from './lib/connection.svelte';
  import type { Store } from './lib/store.svelte';
  import Shell from './Shell.svelte';

  void connection.start();
  const store: Store | null = $derived(connection.store);

  // the server already sent the page with the right theme, so this only matters after a change
  $effect.pre(() => {
    if (store === null) return;
    document.documentElement.dataset.theme = store.settings.web_dark_mode ? 'dark' : 'light';
  });
</script>

{#if store !== null}
  <Shell {store} />
{:else if connection.status === 'expired'}
  <!-- there's no translation without a connection -->
  <main>
    <h1>This page is no longer connected</h1>
    <p>Open the window again from the tray icon.</p>
  </main>
{/if}

<style>
  main {
    display: grid;
    place-content: center;
    gap: var(--space-2);
    min-height: 100vh;
    padding: var(--space-4);
    text-align: center;
  }
</style>
