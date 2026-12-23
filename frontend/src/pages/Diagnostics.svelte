<script lang="ts">
  import type { Store } from '../lib/store.svelte';
  import { formatTime } from '../lib/time';

  const { store }: { store: Store } = $props();
  const lines = $derived([...store.items.log.values()].reverse());
  const websockets = $derived(
    [...store.items.websockets.values()].sort((a, b) => Number(a.id) - Number(b.id)),
  );
</script>

<div class="page">
  <h1>{store.text('gui.web.diagnostics')}</h1>
  <section class="card">
    <h2>{store.text('gui.websocket.name')}</h2>
    <ul class="websockets">
      {#each websockets as { id, status, topics } (id)}
        <li>
          <span class="muted">{store.label('gui.websocket.websocket').replace('{id}', String(Number(id) + 1))}</span>
          <span>{status}</span>
          <span class="muted numbers">{topics}/50</span>
        </li>
      {:else}
        <li class="muted">–</li>
      {/each}
    </ul>
  </section>
  <section class="card">
    <h2>{store.text('gui.output')}</h2>
    <!-- the newest line comes first, so there's no need to follow the end of the list -->
    <ul>
      {#each lines as line (line.id)}
        <li class="line">
          <time class="muted numbers">{formatTime(line.time)}</time>
          <span>{line.text}</span>
        </li>
      {/each}
    </ul>
  </section>
</div>

<style>
  .card {
    display: grid;
    gap: var(--space-2);
  }

  .websockets {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(270px, 1fr));
    gap: var(--space-1) var(--space-4);
  }

  .websockets li {
    display: flex;
    gap: var(--space-2);
  }

  .line {
    display: flex;
    gap: var(--space-2);
    padding: var(--space-05) 0;
    content-visibility: auto;
    contain-intrinsic-size: auto 28px;
  }

  .line time {
    flex: none;
  }

  .line span {
    min-width: 0;
    white-space: pre-line;
    user-select: text;
  }
</style>
