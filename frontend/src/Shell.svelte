<script lang="ts">
  import { connection } from './lib/connection.svelte';
  import { isRightToLeft, languageCode } from './lib/languages';
  import { PAGES, type PageName } from './lib/pages';
  import type { Store } from './lib/store.svelte';
  import Campaigns from './pages/Campaigns.svelte';
  import Channels from './pages/Channels.svelte';
  import Diagnostics from './pages/Diagnostics.svelte';
  import Followers from './pages/Followers.svelte';
  import Help from './pages/Help.svelte';
  import Overview from './pages/Overview.svelte';
  import Settings from './pages/Settings.svelte';
  import Icon from './parts/Icon.svelte';
  import Login from './parts/Login.svelte';

  const { store }: { store: Store } = $props();
  let page: PageName = $state('overview');
  let main: HTMLElement | undefined = $state();

  // a changed language is only used after a restart, just like the translation itself
  // svelte-ignore state_referenced_locally
  const language = store.settings.language;
  document.documentElement.lang = languageCode(language);
  document.documentElement.dir = isRightToLeft(language) ? 'rtl' : 'ltr';

  const COMPONENTS = {
    overview: Overview,
    campaigns: Campaigns,
    channels: Channels,
    followers: Followers,
    settings: Settings,
    diagnostics: Diagnostics,
    help: Help,
  };
  const Page = $derived(COMPONENTS[page]);
  const isSecondary = $derived(PAGES.some(({ name, secondary }) => name === page && secondary));

  function open(name: PageName): void {
    page = name;
    main?.scrollTo(0, 0);
  }
</script>

<div class="shell">
  <nav>
    <p class="brand">{store.values.title}</p>
    <ul>
      {#each PAGES as { name, title, secondary } (name)}
        <li class={{ secondary }}>
          <button
            type="button"
            class={{ current: name === (isSecondary ? 'settings' : page) }}
            aria-current={page === name ? 'page' : undefined}
            onclick={() => open(name)}
          >
            <Icon {name} />
            <span>{store.label(title)}</span>
          </button>
        </li>
      {/each}
    </ul>
  </nav>

  <div class="content">
    <header>
      <span class="dot {store.values.icon}"></span>
      <p class="status" role="status">{store.values.status || store.values.login.status}</p>
      {#if store.values.can_minimize}
        <button
          type="button"
          class="button icon"
          title={store.text('gui.tray.minimize')}
          aria-label={store.text('gui.tray.minimize')}
          onclick={() => connection.send({ name: 'minimize' })}
        >
          <Icon name="minimize" />
        </button>
      {/if}
      <button
        type="button"
        class="button icon"
        title={store.text('gui.tray.quit')}
        aria-label={store.text('gui.tray.quit')}
        onclick={() => connection.send({ name: 'quit' })}
      >
        <Icon name="quit" />
      </button>
    </header>

    <div role="alert">
      {#if connection.status === 'lost'}
        <p class="notice">{store.text('gui.web.connection_lost')}</p>
      {:else if connection.status === 'expired'}
        <p class="notice">{store.text('gui.web.session_expired')}</p>
      {:else if connection.error !== null}
        <p class="notice">{connection.error}</p>
      {/if}
    </div>

    <main bind:this={main}>
      {#if store.values.login.code !== null}
        <Login {store} />
      {/if}
      <Page {store} {open} />
    </main>
  </div>
</div>

<style>
  .shell {
    display: grid;
    grid-template-columns: 208px minmax(0, 1fr);
    height: 100vh;
    height: 100dvh;
  }

  nav {
    padding: var(--space-3) var(--space-2);
    border-inline-end: 1px solid var(--color-border-base);
    background: var(--color-background-base);
    overflow-y: auto;
  }

  .brand {
    padding: var(--space-1) var(--space-2) var(--space-3);
    font-weight: var(--font-weight-semibold);
  }

  ul {
    display: grid;
    gap: var(--space-05);
  }

  nav button {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    width: 100%;
    min-height: 42px;
    padding: var(--space-1) var(--space-2);
    border: 0;
    border-radius: var(--border-radius-medium);
    background: none;
    color: var(--color-text-alt-2);
    text-align: start;
    cursor: pointer;
  }

  nav button:hover {
    background: var(--color-background-alt-2);
    color: var(--color-text-base);
  }

  nav button[aria-current] {
    background: var(--color-background-selected);
    color: var(--color-text-link);
  }

  .content {
    display: grid;
    grid-template-rows: auto auto minmax(0, 1fr);
    min-width: 0;
  }

  header {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    padding: var(--space-2) var(--space-4);
    border-bottom: 1px solid var(--color-border-base);
  }

  .status {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .dot {
    flex: none;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--color-text-alt-2);
  }

  .dot.active {
    background: var(--color-fill-success);
  }

  .dot.maint,
  .dot.idle {
    background: var(--color-text-warn);
  }

  .dot.error {
    background: var(--color-text-error);
  }

  .notice {
    padding: var(--space-2) var(--space-4);
    background: var(--color-background-alert);
    color: var(--color-text-overlay);
  }

  main {
    padding: var(--space-4);
    overflow-y: auto;
  }

  main > :global(*) {
    max-width: 1180px;
    margin-inline: auto;
  }

  @media (max-width: 719px) {
    .shell {
      grid-template-rows: minmax(0, 1fr) auto;
      grid-template-columns: minmax(0, 1fr);
    }

    .content {
      grid-row: 1;
    }

    nav {
      padding: var(--space-1);
      border-inline-end: 0;
      border-top: 1px solid var(--color-border-base);
    }

    .brand,
    .secondary {
      display: none;
    }

    ul {
      grid-template-columns: repeat(5, minmax(0, 1fr));
    }

    nav button {
      flex-direction: column;
      justify-content: center;
      gap: var(--space-05);
      min-height: 52px;
      padding: var(--space-1) 0;
      font-size: var(--font-size-6);
      letter-spacing: -0.02em;
      text-align: center;
    }

    nav span {
      max-width: 100%;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    nav button.current {
      background: var(--color-background-selected);
      color: var(--color-text-link);
    }

    header {
      padding: var(--space-2) var(--space-2);
    }

    main {
      padding: var(--space-2);
    }
  }
</style>
