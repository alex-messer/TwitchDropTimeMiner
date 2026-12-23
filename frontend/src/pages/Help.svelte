<script lang="ts">
  import { connection } from '../lib/connection.svelte';
  import type { Store } from '../lib/store.svelte';
  import Icon from '../parts/Icon.svelte';

  const { store }: { store: Store } = $props();
  const LINKS = {
    inventory: 'https://www.twitch.tv/drops/inventory',
    campaigns: 'https://www.twitch.tv/drops/campaigns',
  };
</script>

<div class="page">
  <h1>{store.text('gui.tabs.help')}</h1>
  <section class="card">
    <h2>{store.text('gui.help.links.name')}</h2>
    <div class="toolbar">
      {#each Object.entries(LINKS) as [name, url] (name)}
        <button
          type="button"
          class="button"
          onclick={() => connection.send({ name: 'open_url', url })}
        >
          {store.text(`gui.help.links.${name}`)}
          <Icon name="external" />
        </button>
      {/each}
    </div>
  </section>
  <section class="card">
    <h2>{store.text('gui.help.how_it_works')}</h2>
    <p>{store.text('gui.help.how_it_works_text')}</p>
  </section>
  <section class="card">
    <h2>{store.text('gui.help.getting_started')}</h2>
    <p>{store.text('gui.help.getting_started_text')}</p>
  </section>
  <section class="card">
    <h2>{store.values.login.status}</h2>
    {#if store.values.login.user_id !== null}
      <p class="muted numbers">ID {store.values.login.user_id}</p>
    {/if}
    <p>{store.label('gui.help.invalidate.text')}</p>
    <button
      type="button"
      class="button"
      disabled={!store.values.login.can_logout}
      onclick={() => connection.send({ name: 'logout' })}
    >
      {store.text('gui.help.invalidate.button')}
    </button>
  </section>
</div>

<style>
  .card {
    display: grid;
    gap: var(--space-2);
    justify-items: start;
  }

  p {
    max-width: 75ch;
    white-space: pre-line;
  }
</style>
