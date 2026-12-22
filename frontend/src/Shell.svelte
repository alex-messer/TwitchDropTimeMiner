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
    padding: 14px 10px;
    border-inline-end: 1px solid var(--line);
    background: var(--surface);
    overflow-y: auto;
  }

  .brand {
    padding: 4px 12px 16px;
    font-weight: 650;
  }

  ul {
    display: grid;
    gap: 2px;
  }

  nav button {
    display: flex;
    align-items: center;
    gap: 12px;
    width: 100%;
    min-height: 42px;
    padding: 6px 12px;
    border: 0;
    border-radius: 9px;
    background: none;
    color: var(--muted);
    text-align: start;
    cursor: pointer;
  }

  nav button:hover {
    color: var(--text);
  }

  nav button[aria-current] {
    background: var(--accent-soft);
    color: var(--accent-strong);
  }

  .content {
    display: grid;
    grid-template-rows: auto auto minmax(0, 1fr);
    min-width: 0;
  }

  header {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 10px 20px;
    border-bottom: 1px solid var(--line);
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
    background: var(--muted);
  }

  .dot.active {
    background: var(--good);
  }

  .dot.maint,
  .dot.idle {
    background: var(--warn);
  }

  .dot.error {
    background: var(--bad);
  }

  .notice {
    padding: 10px 20px;
    background: #3a2430;
    color: #ffd9db;
  }

  main {
    padding: 20px;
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
      padding: 4px;
      border-inline-end: 0;
      border-top: 1px solid var(--line);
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
      gap: 3px;
      min-height: 52px;
      padding: 4px 0;
      font-size: 0.7rem;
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
      background: var(--accent-soft);
      color: var(--accent-strong);
    }

    header {
      padding: 8px 12px;
    }

    main {
      padding: 12px;
    }
  }
</style>
