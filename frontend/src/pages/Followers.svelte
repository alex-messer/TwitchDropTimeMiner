<script lang="ts" module>
  const VALUES = ['points', 'change', 'earned', 'claimed', 'streak'] as const;
  type Value = (typeof VALUES)[number];

  // kept while other pages are open
  let sortKey: '' | 'name' | 'game' | 'viewers' | Value = $state('');
</script>

<script lang="ts">
  import { connection } from '../lib/connection.svelte';
  import { sortedBy } from '../lib/lists';
  import type { Follower } from '../lib/protocol';
  import type { Store } from '../lib/store.svelte';
  import { formatNumber } from '../lib/time';
  import ChannelCard from '../parts/ChannelCard.svelte';
  import Icon from '../parts/Icon.svelte';
  import SortSelect from '../parts/SortSelect.svelte';

  const { store }: { store: Store } = $props();
  const followers = $derived.by(() => {
    const items = [...store.items.followers.values()];
    const key = sortKey;
    return key === '' ? items : sortedBy(items, (follower) => follower[key]);
  });
  const options = $derived({
    '': store.text('gui.web.unsorted'),
    name: store.text('gui.followers.channel'),
    game: store.text('gui.followers.game'),
    viewers: store.text('gui.followers.viewers'),
    ...Object.fromEntries(VALUES.map((name) => [name, store.text(`gui.followers.${name}`)])),
  });

  function valueText(follower: Follower, name: Value): string {
    const value = follower[name];
    if (value === null) return '–';
    const sign = (name === 'change' || name === 'earned') && value > 0 ? '+' : '';
    return sign + formatNumber(value);
  }
</script>

<div class="page wide">
  <div class="toolbar">
    <h1>{store.text('gui.followers.name')}</h1>
    <span class="spacer"></span>
    <span class="muted" role="status">{store.values.followers_status}</span>
    <SortSelect label={store.text('gui.web.sort_by')} {options} bind:value={sortKey} />
    <button
      type="button"
      class="button"
      onclick={() => connection.send({ name: 'refresh_followers' })}
    >
      <Icon name="refresh" />
      {store.text('gui.followers.refresh')}
    </button>
  </div>
  <ul class="grid">
    {#each followers as follower (follower.id)}
      <!-- only the channels that are live are listed -->
      <ChannelCard {store} channel={follower} status="online">
        {#snippet title()}
          <button
            type="button"
            onclick={() => connection.send({ name: 'open_url', url: follower.url })}
          >
            {follower.name}
          </button>
        {/snippet}
        <p class="muted title" title={follower.title}>{follower.title}</p>
        <dl>
          {#each VALUES as name (name)}
            <div>
              <dt class="muted">{store.text(`gui.followers.${name}`)}</dt>
              <dd
                class={[
                  'numbers',
                  name === 'change' && (follower.change ?? 0) > 0 && 'good',
                  name === 'change' && (follower.change ?? 0) < 0 && 'bad',
                ]}
              >
                {valueText(follower, name)}
              </dd>
            </div>
          {/each}
        </dl>
      </ChannelCard>
    {/each}
  </ul>
</div>

<style>
  button:not(.button) {
    padding: 0;
    border: 0;
    background: none;
    color: var(--color-text-link);
    font-weight: var(--font-weight-semibold);
    text-align: start;
    cursor: pointer;
  }

  .title {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  dl {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: var(--space-2);
  }

  dt {
    font-size: var(--font-size-5);
  }

  dd {
    font-weight: var(--font-weight-semibold);
  }

  .good {
    color: var(--color-text-success);
  }

  .bad {
    color: var(--color-text-error);
  }
</style>
