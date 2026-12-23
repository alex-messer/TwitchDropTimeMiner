<script lang="ts">
  import { connection } from '../lib/connection.svelte';
  import { PAGES, type PageName } from '../lib/pages';
  import type { PriorityMode } from '../lib/protocol';
  import type { Store } from '../lib/store.svelte';
  import GameList from '../parts/GameList.svelte';
  import Icon from '../parts/Icon.svelte';
  import NotificationForm from '../parts/NotificationForm.svelte';
  import Switch from '../parts/Switch.svelte';

  const { store, open }: { store: Store; open: (page: PageName) => void } = $props();
  const MODES: [PriorityMode, string][] = [
    ['priority_only', 'priority_only'],
    ['ending_soonest', 'ending_soonest'],
    ['low_avbl_first', 'low_availability'],
  ];
  const settings = $derived(store.settings);
  // follows the saved address, until the user types something
  const savedProxy = $derived(settings.proxy);
  let proxy = $derived(savedProxy);

  function saveProxy(event: SubmitEvent): void {
    event.preventDefault();
    void connection.send({ name: 'set_setting', key: 'proxy', value: proxy });
  }
</script>

<div class="page">
  <h1>{store.text('gui.tabs.settings')}</h1>
  <div class="more toolbar">
    {#each PAGES.filter((page) => page.secondary) as page (page.name)}
      <button type="button" class="button" onclick={() => open(page.name)}>
        <Icon name={page.name} />
        {store.text(page.title)}
      </button>
    {/each}
  </div>

  <section class="card reload">
    <p>{store.label('gui.settings.reload_text')}</p>
    <button
      type="button"
      class="button primary"
      onclick={() => connection.send({ name: 'reload' })}
    >
      {store.text('gui.settings.reload')}
    </button>
  </section>

  <div class="columns">
    <div class="page">
      <section class="card">
        <h2>{store.text('gui.settings.general.name')}</h2>
        <label class="row">
          <span>{store.label('gui.settings.general.priority_mode')}</span>
          <select
            class="field"
            value={settings.priority_mode}
            onchange={(event) =>
              connection.send({
                name: 'set_setting',
                key: 'priority_mode',
                value: event.currentTarget.value as PriorityMode,
              })}
          >
            {#each MODES as [mode, text] (mode)}
              <option value={mode}>{store.text(`gui.settings.priority_modes.${text}`)}</option>
            {/each}
          </select>
        </label>
        <label class="row">
          <span>
            {store.text('gui.web.language')}
            <span class="muted small hint">{store.text('gui.web.restart_required')}</span>
          </span>
          <select
            class="field"
            value={settings.language}
            onchange={(event) =>
              connection.send({
                name: 'set_setting',
                key: 'language',
                value: event.currentTarget.value,
              })}
          >
            {#each store.values.languages as language (language)}
              <option>{language}</option>
            {/each}
          </select>
        </label>
        <Switch {store} name="web_dark_mode" label="gui.settings.general.dark_mode" />
        <Switch {store} name="autoclaim_points" label="gui.settings.general.autoclaim_points" />
        <Switch {store} name="extend_streaks" label="gui.settings.general.extend_streaks" />
        <Switch {store} name="auto_restart" label="gui.settings.general.auto_restart" />
        {#if store.values.can_autostart}
          <Switch {store} name="autostart" label="gui.settings.general.autostart" />
        {/if}
        {#if store.values.can_minimize}
          {#if store.values.can_autostart}
            <Switch {store} name="autostart_tray" label="gui.settings.general.tray" />
          {/if}
          <Switch
            {store}
            name="tray_notifications"
            label="gui.settings.general.tray_notifications"
          />
        {/if}
        <form onsubmit={saveProxy}>
          <label for="proxy">{store.label('gui.settings.general.proxy')}</label>
          <div class="toolbar">
            <input
              id="proxy"
              class="field"
              dir="ltr"
              placeholder="http://username:password@address:port"
              autocomplete="off"
              spellcheck="false"
              bind:value={proxy}
            />
            <button class="button">{store.text('gui.web.save')}</button>
          </div>
        </form>
      </section>
      <section class="card">
        <h2>{store.text('gui.settings.advanced.name')}</h2>
        <p class="warning">{store.text('gui.settings.advanced.warning_text')}</p>
        <Switch
          {store}
          name="enable_badges_emotes"
          label="gui.settings.advanced.enable_badges_emotes"
        />
        <Switch
          {store}
          name="available_drops_check"
          label="gui.settings.advanced.available_drops_check"
        />
      </section>
    </div>
    <div class="page">
      <GameList {store} name="priority" />
      <GameList {store} name="exclude" />
      <NotificationForm {store} />
    </div>
  </div>
</div>

<style>
  .more {
    display: none;
  }

  .columns {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: var(--space-3);
  }

  .card {
    display: grid;
    gap: var(--space-1);
  }

  .card h2 {
    margin-bottom: var(--space-1);
  }

  .reload {
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: var(--space-3);
  }

  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-1) var(--space-3);
    min-height: var(--button-size-touch);
  }

  form {
    display: grid;
    gap: var(--space-1);
    margin-top: var(--space-2);
  }

  form .field {
    flex: 1;
  }

  .small {
    font-size: var(--font-size-5);
  }

  .hint {
    display: block;
  }

  .warning {
    color: var(--color-text-warn);
    white-space: pre-line;
  }

  @media (max-width: 899px) {
    .columns {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  @media (max-width: 719px) {
    .more {
      display: flex;
    }
  }
</style>
