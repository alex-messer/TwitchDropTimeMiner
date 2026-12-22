<script lang="ts">
  import { connection } from './lib/connection.svelte';
  import type { Store } from './lib/store.svelte';
  import Shell from './Shell.svelte';

  void connection.start();
  const store: Store | null = $derived(connection.store);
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
    gap: 8px;
    min-height: 100vh;
    padding: 24px;
    text-align: center;
  }
</style>
