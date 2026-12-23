<script lang="ts" module>
  // kept while other pages are open
  let sortKey: '' | 'name' | 'status' | 'game' | 'viewers' = $state('');
</script>

<script lang="ts">
  import { connection } from '../lib/connection.svelte';
  import { sortedBy } from '../lib/lists';
  import type { Channel } from '../lib/protocol';
  import type { Store } from '../lib/store.svelte';
  import { formatNumber } from '../lib/time';
  import SortSelect from '../parts/SortSelect.svelte';

  const { store }: { store: Store } = $props();
  const TONES = { online: 'good', pending: 'warn', offline: '' };

  const STATUS_ORDER = { online: '0', pending: '1', offline: '2' };

  const channels = $derived.by(() => {
    const items = [...store.items.channels.values()];
    if (sortKey === '') return items;
    if (sortKey === 'status') return sortedBy(items, ({ status }) => STATUS_ORDER[status]);
    const key = sortKey;
    return sortedBy(items, (channel) => channel[key]);
  });
  const options = $derived({
    '': store.text('gui.web.unsorted'),
    name: store.text('gui.channels.headings.channel'),
    status: store.text('gui.channels.headings.status'),
    game: store.text('gui.channels.headings.game'),
    viewers: store.text('gui.channels.headings.viewers'),
  });
  const statusTexts = $derived({
    online: store.label('gui.channels.online'),
    pending: store.label('gui.channels.pending'),
    offline: store.label('gui.channels.offline'),
  });
  const switchText = $derived(store.text('gui.channels.switch'));

  function select(channel: Channel | null): void {
    void connection.send({ name: 'switch_channel', id: channel?.id ?? null });
  }
</script>

<div class="page">
  <div class="toolbar">
    <h1>{store.label('gui.channels.name')}</h1>
    <span class="muted numbers">{channels.length}</span>
    <span class="spacer"></span>
    {#if store.values.selected !== null}
      <button type="button" class="button" onclick={() => select(null)}>
        {store.text('gui.web.automatic')}
      </button>
    {/if}
    <SortSelect label={store.text('gui.web.sort_by')} {options} bind:value={sortKey} />
  </div>
  <ul>
    {#each channels as channel (channel.id)}
      <li class={{ watching: channel.id === store.values.watching }}>
        <div class="name">
          <p>
            {channel.name}
            {#if channel.id === store.values.watching}
              <span class="tag good">{store.text('gui.web.watching')}</span>
            {/if}
          </p>
          <p class="muted">{channel.game}</p>
        </div>
        <span class="tag {TONES[channel.status]}">{statusTexts[channel.status]}</span>
        <span class="viewers numbers">
          {channel.viewers === null ? '' : formatNumber(channel.viewers)}
        </span>
        <button
          type="button"
          class="button"
          aria-label="{switchText}: {channel.name}"
          aria-pressed={channel.id === store.values.selected}
          onclick={() => select(channel)}
        >
          {switchText}
        </button>
      </li>
    {:else}
      <li class="empty">{store.text('gui.web.no_channels')}</li>
    {/each}
  </ul>
</div>

<style>
  ul {
    border: 1px solid var(--color-border-base);
    border-radius: var(--border-radius-medium);
    background: var(--color-background-base);
    overflow: hidden;
  }

  li {
    display: flex;
    align-items: center;
    gap: var(--space-3);
    padding: var(--space-2) var(--space-3);
    border-top: 1px solid var(--color-border-base);
    content-visibility: auto;
    contain-intrinsic-size: auto 62px;
  }

  li:first-child {
    border-top: 0;
  }

  .watching {
    background: var(--color-background-selected);
  }

  .name {
    flex: 1;
    min-width: 0;
  }

  .viewers {
    width: 5em;
    text-align: end;
  }

  .empty {
    display: block;
  }

  [aria-pressed='true'] {
    border-color: var(--color-border-input-focus);
    color: var(--color-text-link);
  }

  @media (max-width: 519px) {
    li {
      flex-wrap: wrap;
      gap: var(--space-1) var(--space-2);
      contain-intrinsic-size: auto 104px;
    }

    .name {
      flex-basis: 100%;
    }

    .viewers {
      flex: 1;
      width: auto;
      text-align: start;
    }
  }
</style>
