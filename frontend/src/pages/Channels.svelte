<script lang="ts" module>
  // kept while other pages are open
  let sortKey: '' | 'name' | 'status' | 'game' | 'viewers' = $state('');
</script>

<script lang="ts">
  import { connection } from '../lib/connection.svelte';
  import { sortedBy } from '../lib/lists';
  import type { Channel } from '../lib/protocol';
  import type { Store } from '../lib/store.svelte';
  import ChannelCard from '../parts/ChannelCard.svelte';
  import SortSelect from '../parts/SortSelect.svelte';

  const { store }: { store: Store } = $props();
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
  const switchText = $derived(store.text('gui.channels.switch'));

  function select(channel: Channel | null): void {
    void connection.send({ name: 'switch_channel', id: channel?.id ?? null });
  }
</script>

<div class="page wide">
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
  {#if channels.length === 0}
    <p class="empty">{store.text('gui.web.no_channels')}</p>
  {/if}
  <ul class="grid">
    {#each channels as channel (channel.id)}
      <ChannelCard
        {store}
        {channel}
        status={channel.status}
        watching={channel.id === store.values.watching}
      >
        <button
          type="button"
          class="button"
          aria-label="{switchText}: {channel.name}"
          aria-pressed={channel.id === store.values.selected}
          onclick={() => select(channel)}
        >
          {switchText}
        </button>
      </ChannelCard>
    {/each}
  </ul>
</div>

<style>
  [aria-pressed='true'] {
    border-color: var(--color-border-input-focus);
    color: var(--color-text-link);
  }
</style>
