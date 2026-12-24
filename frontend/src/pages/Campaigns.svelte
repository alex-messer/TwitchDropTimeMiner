<script lang="ts" module>
  import type { Filters } from '../lib/campaigns';

  // kept while other pages are open
  let filters: Filters | null = $state(null);
  let search = $state('');
</script>

<script lang="ts">
  import { defaultFilters, isVisible } from '../lib/campaigns';
  import { minuteClock } from '../lib/clock.svelte';
  import { connection } from '../lib/connection.svelte';
  import { columnCount, masonry } from '../lib/masonry';
  import type { Campaign } from '../lib/protocol';
  import type { Store } from '../lib/store.svelte';
  import CampaignCard from '../parts/CampaignCard.svelte';
  import Icon from '../parts/Icon.svelte';

  const { store }: { store: Store } = $props();
  const NAMES = ['not_linked', 'upcoming', 'expired', 'excluded', 'finished'] as const;
  // of a column and between them, in pixels
  const MIN_WIDTH = 460;
  const GAP = 15;

  const active: Filters = $derived(filters ?? defaultFilters(store.settings.priority_mode));
  const now = $derived(minuteClock.now);
  const visible = $derived(
    [...store.items.campaigns.values()].filter((campaign) =>
      isVisible(campaign, active, store.settings, search, now),
    ),
  );
  let width = $state(0);
  const columns = $derived(masonry(visible, columnCount(width, MIN_WIDTH, GAP), estimatedHeight));

  /** In rows of drops. Measuring the cards would move them around while they're loading. */
  function estimatedHeight({ drops }: Campaign): number {
    return 3 + drops.length;
  }
</script>

<div class="page wide">
  <div class="toolbar">
    <h1>{store.text('gui.web.campaigns')}</h1>
    <span class="muted numbers">{visible.length} / {store.items.campaigns.size}</span>
    <span class="spacer"></span>
    <button type="button" class="button" onclick={() => connection.send({ name: 'reload' })}>
      <Icon name="refresh" />
      {store.text('gui.settings.reload')}
    </button>
  </div>
  <div class="toolbar">
    <input
      type="search"
      class="field"
      placeholder={store.text('gui.web.search')}
      aria-label={store.text('gui.web.search')}
      bind:value={search}
    />
    <div class="toolbar" role="group" aria-label={store.label('gui.inventory.filter.name')}>
      {#each NAMES as name (name)}
        <button
          type="button"
          class="button filter"
          aria-pressed={active[name]}
          onclick={() => (filters = { ...active, [name]: !active[name] })}
        >
          {store.text(`gui.inventory.filter.${name}`)}
        </button>
      {/each}
    </div>
  </div>
  {#if store.values.stale}
    <p class="muted" role="status">{store.text('gui.web.stale')}</p>
  {/if}
  {#if visible.length === 0}
    <p class="empty">{store.text('gui.web.no_campaigns')}</p>
  {/if}
  <div class="masonry" bind:clientWidth={width}>
    {#each columns as column, index (index)}
      <div class="column">
        {#each column as campaign (campaign.id)}
          <CampaignCard {store} {campaign} {now} />
        {/each}
      </div>
    {/each}
  </div>
</div>

<style>
  .field {
    flex: 1 1 240px;
  }

  .masonry {
    display: flex;
    gap: var(--space-3);
    align-items: flex-start;
  }

  .column {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    flex: 1;
    gap: var(--space-3);
    min-width: 0;
    /* the cards adapt to the width of the column */
    container-type: inline-size;
  }

  .filter {
    color: var(--color-text-alt-2);
  }

  .filter[aria-pressed='true'] {
    border-color: var(--color-border-input-focus);
    background: var(--color-background-selected);
    color: var(--color-text-link);
  }

  .filter::before {
    width: 8px;
    height: 8px;
    border: 1px solid currentColor;
    border-radius: 50%;
    content: '';
  }

  .filter[aria-pressed='true']::before {
    background: currentColor;
  }
</style>
