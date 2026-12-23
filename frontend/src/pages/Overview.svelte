<script lang="ts">
  import { rewardsText, upNext } from '../lib/campaigns';
  import { minuteClock, secondClock } from '../lib/clock.svelte';
  import type { PageName } from '../lib/pages';
  import type { Store } from '../lib/store.svelte';
  import {
    formatDateTime,
    formatDuration,
    formatNumber,
    formatPercent,
    formatTime,
    remainingSeconds,
    secondsLeft,
  } from '../lib/time';
  import Picture from '../parts/Picture.svelte';

  const { store, open }: { store: Store; open: (page: PageName) => void } = $props();

  const drop = $derived(store.values.drop);
  const seconds = $derived(
    drop?.counting === true
      ? secondsLeft(drop, secondClock.monotonic - store.dropTime)
      : (drop?.seconds ?? 0),
  );
  const remaining = (minutes: number): string =>
    store.text('gui.progress.remaining', {
      time: formatDuration(remainingSeconds(minutes, seconds)),
    });
  const watching = $derived(
    store.values.watching === null ? undefined : store.items.channels.get(store.values.watching),
  );
  const next = $derived(
    upNext(
      store.items.campaigns.values(),
      store.settings,
      drop?.campaign_id,
      minuteClock.now,
    ).slice(0, 4),
  );
  const lastLines = $derived([...store.items.log.values()].slice(-5).reverse());
</script>

<div class="page">
  <section class="card current">
    <h2 class="muted">{store.text('gui.web.current_drop')}</h2>
    {#if drop !== null}
      <div class="reward">
        {#each drop.rewards.slice(0, 2) as reward (reward.image)}
          <Picture id={reward.image} width={96} height={96} />
        {/each}
        <div>
          <h1>{rewardsText(drop.rewards)}</h1>
          <p class="muted">{drop.game} · {drop.campaign}</p>
        </div>
        <p class="percent numbers">{formatPercent(drop.progress)}</p>
      </div>
      <progress value={drop.progress} aria-label={rewardsText(drop.rewards)}></progress>
      <p class="muted numbers">{remaining(drop.remaining_minutes)}</p>
      <div class="campaign">
        <div class="toolbar">
          <span>
            {store.text('gui.web.drops_claimed', {
              claimed: drop.claimed_drops,
              total: drop.total_drops,
            })}
          </span>
          <span class="spacer"></span>
          <span class="muted numbers">{remaining(drop.campaign_remaining_minutes)}</span>
        </div>
        <progress value={drop.campaign_progress} aria-label={drop.campaign}></progress>
      </div>
    {:else}
      <p class="nothing">{store.text('gui.web.nothing_mined')}</p>
    {/if}
  </section>

  <div class="columns">
    <section class="card">
      <h2 class="muted">{store.text('gui.web.watching')}</h2>
      {#if watching !== undefined}
        <p class="channel">{watching.name}</p>
        <p class="muted">{watching.game}</p>
        {#if watching.viewers !== null}
          <p class="muted numbers">
            {store.label('gui.channels.headings.viewers')}: {formatNumber(watching.viewers)}
          </p>
        {/if}
      {:else}
        <p class="muted">–</p>
      {/if}
      <button type="button" class="button" onclick={() => open('channels')}>
        {store.text('gui.channels.switch')}
      </button>
    </section>

    <section class="card">
      <h2 class="muted">{store.text('gui.web.up_next')}</h2>
      <p class="muted small">{store.text('gui.web.up_next_hint')}</p>
      <ol>
        {#each next as campaign (campaign.id)}
          <li>
            <Picture id={campaign.image} width={36} height={48} />
            <div>
              <p>{campaign.game}</p>
              <p class="muted small">
                {store.text('gui.inventory.ends', { time: formatDateTime(campaign.ends_at) })}
              </p>
            </div>
          </li>
        {:else}
          <li class="muted">–</li>
        {/each}
      </ol>
    </section>
  </div>

  <section class="card">
    <h2 class="muted">{store.text('gui.output')}</h2>
    <ul class="log">
      {#each lastLines as line (line.id)}
        <li><time class="muted numbers">{formatTime(line.time)}</time> <span>{line.text}</span></li>
      {/each}
    </ul>
  </section>
</div>

<style>
  .card,
  .campaign {
    display: grid;
    gap: var(--space-2);
    align-content: start;
  }

  .card > .button {
    justify-self: start;
  }

  .current {
    padding: var(--space-4);
  }

  .current > :global(progress) {
    height: 14px;
    border-radius: var(--border-radius-rounded);
  }

  .reward {
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }

  .reward > div {
    flex: 1;
    min-width: 0;
  }

  .percent {
    font-size: var(--font-size-1);
    font-weight: var(--font-weight-semibold);
    color: var(--color-text-link);
    white-space: nowrap;
  }

  .campaign {
    margin-top: var(--space-1);
    padding-top: var(--space-3);
    border-top: 1px solid var(--color-border-base);
  }

  .nothing {
    padding: var(--space-6) 0;
    font-size: var(--font-size-3);
  }

  .columns {
    display: grid;
    grid-template-columns: minmax(0, 2fr) minmax(0, 3fr);
    gap: var(--space-3);
  }

  .channel {
    font-size: var(--font-size-3);
    font-weight: var(--font-weight-semibold);
  }

  ol {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
    gap: var(--space-2);
  }

  ol li {
    display: flex;
    align-items: center;
    gap: var(--space-2);
  }

  .small {
    font-size: var(--font-size-5);
  }

  .log {
    display: grid;
    gap: var(--space-1);
  }

  .log span {
    white-space: pre-line;
  }

  @media (max-width: 719px) {
    .columns {
      grid-template-columns: minmax(0, 1fr);
    }

    .current {
      padding: var(--space-3);
    }

    .reward {
      flex-wrap: wrap;
      gap: var(--space-2);
    }

    .reward > :global(img) {
      width: 64px;
      height: 64px;
    }

    .percent {
      flex-basis: 100%;
    }
  }
</style>
