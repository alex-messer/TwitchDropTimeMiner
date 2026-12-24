<script lang="ts">
  import type { Snippet } from 'svelte';
  import type { Channel } from '../lib/protocol';
  import type { Store } from '../lib/store.svelte';
  import { formatNumber } from '../lib/time';
  import Picture from './Picture.svelte';

  interface Props {
    store: Store;
    channel: Pick<Channel, 'name' | 'logo' | 'game' | 'viewers'>;
    status: Channel['status'];
    watching?: boolean;
    /** Replaces the plain name. */
    title?: Snippet;
    children: Snippet;
  }

  const { store, channel, status, watching = false, title, children }: Props = $props();
  const TONES = { online: 'good', pending: 'warn', offline: '' };
</script>

<li class={['card', { watching }]}>
  <div class="head">
    <!-- the letter is seen as long as there's no logo -->
    <span class="logo" aria-hidden="true">
      {channel.name.slice(0, 1).toUpperCase()}
      {#if channel.logo !== ''}
        <Picture id={channel.logo} width={56} height={56} />
      {/if}
    </span>
    <div class="about">
      <h2>{#if title}{@render title()}{:else}{channel.name}{/if}</h2>
      <p class="muted">{channel.game}</p>
      <p class="facts">
        <span class="tag {TONES[status]}">{store.label(`gui.channels.${status}`)}</span>
        {#if watching}
          <span class="tag good">{store.text('gui.web.watching')}</span>
        {/if}
        {#if channel.viewers !== null}
          <span class="numbers">
            {formatNumber(channel.viewers)}
            <span class="muted">{store.text('gui.channels.headings.viewers')}</span>
          </span>
        {/if}
      </p>
    </div>
  </div>
  {@render children()}
</li>

<style>
  li {
    display: grid;
    grid-template-rows: 1fr;
    gap: var(--space-2);
    align-content: space-between;
    /* cards outside of the window aren't laid out or painted */
    content-visibility: auto;
    contain-intrinsic-size: auto 150px;
  }

  .watching {
    background: var(--color-background-selected);
  }

  .head {
    display: flex;
    gap: var(--space-3);
  }

  .logo {
    position: relative;
    display: grid;
    flex: none;
    place-items: center;
    width: 56px;
    height: 56px;
    border-radius: 50%;
    background: var(--color-background-alt-2);
    color: var(--color-text-alt-2);
    font-size: var(--font-size-2);
    overflow: hidden;
  }

  .logo > :global(img) {
    position: absolute;
    inset: 0;
  }

  .about {
    display: grid;
    flex: 1;
    gap: var(--space-05);
    align-content: start;
    min-width: 0;
  }

  h2 {
    font-size: var(--font-size-4);
  }

  .facts {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-1) var(--space-2);
    margin-top: var(--space-1);
  }
</style>
