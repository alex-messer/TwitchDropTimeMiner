<script lang="ts">
  import { campaignStatus, rewardsText } from '../lib/campaigns';
  import { connection } from '../lib/connection.svelte';
  import type { Campaign, Drop } from '../lib/protocol';
  import type { Store } from '../lib/store.svelte';
  import { formatDateTime, formatNumber } from '../lib/time';
  import Picture from './Picture.svelte';

  const { store, campaign, now }: { store: Store; campaign: Campaign; now: number } = $props();
  const TONES = { active: 'good', upcoming: 'warn', expired: 'bad' };
  const VISIBLE_CHANNELS = 5;

  const status = $derived(campaignStatus(campaign, now));
  const hidden = $derived(Math.max(0, campaign.channels.length - VISIBLE_CHANNELS));
  const channels = $derived(
    campaign.channels.slice(0, VISIBLE_CHANNELS).join(', ') ||
      store.text('gui.inventory.all_channels'),
  );

  function progressText(drop: Drop): string {
    if (drop.claimed) return store.label('gui.inventory.status.claimed');
    if (drop.claimable) return store.label('gui.inventory.status.ready_to_claim');
    return store.text('gui.web.minutes', {
      current: formatNumber(drop.minutes),
      total: formatNumber(drop.required_minutes),
    });
  }
</script>

<article class="card">
  <Picture id={campaign.image} width={84} height={112} />
  <div class="details">
    <div>
      <h2>{campaign.game}</h2>
      <p class="muted">{campaign.name}</p>
    </div>
    <p class="tags">
      <span class="tag {TONES[status]}">{store.label(`gui.inventory.status.${status}`)}</span>
      {#if campaign.eligible}
        <span class="tag good">{store.label('gui.inventory.status.linked')}</span>
      {:else}
        <span class="tag bad">{store.label('gui.inventory.status.not_linked')}</span>
        <button
          type="button"
          class="link"
          onclick={() => connection.send({ name: 'open_url', url: campaign.link_url })}
        >
          {store.text('gui.web.link_account')}
        </button>
      {/if}
    </p>
    <p class="muted small">
      {#if status === 'upcoming'}
        {store.text('gui.inventory.starts', { time: formatDateTime(campaign.starts_at) })}
      {:else}
        {store.text('gui.inventory.ends', { time: formatDateTime(campaign.ends_at) })}
      {/if}
    </p>
    <p class="muted small">
      {store.text('gui.inventory.allowed_channels')}
      {channels}
      {#if hidden > 0}{store.text('gui.inventory.and_more', { amount: hidden })}{/if}
    </p>
  </div>
  <ul>
    {#each campaign.drops as drop (drop.id)}
      <li>
        {#each drop.rewards.slice(0, 1) as reward (reward.image)}
          <Picture id={reward.image} width={48} height={48} />
        {/each}
        <div>
          <h3>{rewardsText(drop.rewards)}</h3>
          <progress
            class={{ done: drop.claimed }}
            max={Math.max(drop.required_minutes, 1)}
            value={drop.minutes}
            aria-label={rewardsText(drop.rewards)}
          ></progress>
          <p class="muted small numbers">{progressText(drop)}</p>
        </div>
      </li>
    {/each}
  </ul>
</article>

<style>
  article {
    display: grid;
    grid-template-columns: auto minmax(0, 5fr) minmax(0, 6fr);
    gap: var(--space-3);
    /* cards outside of the window aren't laid out or painted */
    content-visibility: auto;
    contain-intrinsic-size: auto 180px;
  }

  .details {
    display: grid;
    gap: var(--space-2);
    align-content: start;
  }

  .tags {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2);
  }

  .small {
    font-size: var(--font-size-5);
  }

  .link {
    padding: var(--space-05) 0;
    border: 0;
    background: none;
    color: var(--color-text-link);
    text-decoration: underline;
    cursor: pointer;
  }

  ul {
    display: grid;
    gap: var(--space-2);
    align-content: start;
  }

  li {
    display: flex;
    gap: var(--space-2);
  }

  li > div {
    display: grid;
    flex: 1;
    gap: var(--space-1);
    min-width: 0;
  }

  h3 {
    font-size: var(--font-size-4);
  }

  @container (max-width: 759px) {
    article {
      grid-template-columns: auto minmax(0, 1fr);
      contain-intrinsic-size: auto 330px;
    }

    ul {
      grid-column: 1 / -1;
    }
  }

  @media (max-width: 719px) {
    article > :global(img) {
      width: 60px;
      height: 80px;
    }
  }
</style>
