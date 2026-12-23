<script lang="ts">
  import { connection } from '../lib/connection.svelte';
  import type { NotificationEvent, Notifications } from '../lib/protocol';
  import type { Store } from '../lib/store.svelte';

  const { store }: { store: Store } = $props();
  const EVENTS: NotificationEvent[] = ['claimed_drop', 'fatal_error'];
  type TextField = 'smtp_host' | 'smtp_user' | 'smtp_password' | 'smtp_from' | 'smtp_to';
  const SERVER_FIELDS: TextField[] = ['smtp_user', 'smtp_password', 'smtp_from', 'smtp_to'];

  // every change of any setting sends all of them, which must not undo what the user types
  const saved = $derived(JSON.stringify(store.settings.notifications));
  let form = $derived.by(() => {
    const fields = $state(JSON.parse(saved) as Notifications);
    return fields;
  });

  const text = (name: string): string => store.text(`gui.notifications.${name}`);

  function save(event: SubmitEvent): void {
    event.preventDefault();
    void connection.send({
      name: 'set_setting',
      key: 'notifications',
      value: $state.snapshot(form),
    });
  }
</script>

{#snippet events(name: 'webhook_events' | 'email_events')}
  <div class="events">
    {#each EVENTS as event (event)}
      <label>
        <input type="checkbox" value={event} bind:group={form[name]} />
        {text(event)}
      </label>
    {/each}
  </div>
{/snippet}

{#snippet field(name: TextField)}
  <label class="entry">
    <span>{text(name)}</span>
    <input
      class="field"
      type={name === 'smtp_password' ? 'password' : 'text'}
      dir="ltr"
      autocomplete="off"
      spellcheck="false"
      bind:value={form[name]}
    />
  </label>
{/snippet}

<section class="card">
  <h2>{text('name')}</h2>
  <form onsubmit={save}>
    <fieldset>
      <legend>{text('webhook')}</legend>
      <label class="entry">
        <span>{text('webhook_url')}</span>
        <input
          class="field"
          dir="ltr"
          placeholder="https://discord.com/api/webhooks/..."
          autocomplete="off"
          spellcheck="false"
          bind:value={form.webhook_url}
        />
      </label>
      {@render events('webhook_events')}
    </fieldset>
    <fieldset>
      <legend>{text('email')}</legend>
      <div class="server">
        {@render field('smtp_host')}
        <label class="entry">
          <span>{text('smtp_port')}</span>
          <input
            class="field"
            type="number"
            min="1"
            max="65535"
            required
            bind:value={form.smtp_port}
          />
        </label>
      </div>
      {#each SERVER_FIELDS as name (name)}
        {@render field(name)}
      {/each}
      {@render events('email_events')}
    </fieldset>
    <div class="toolbar">
      <button class="button primary">{store.text('gui.web.save')}</button>
      <button
        type="button"
        class="button"
        onclick={() => connection.send({ name: 'test_notification' })}
      >
        {text('send_test')}
      </button>
    </div>
    <p class="muted" role="status">{store.values.notification_test || text('hint')}</p>
  </form>
</section>

<style>
  form,
  fieldset {
    display: grid;
    gap: var(--space-2);
    min-width: 0;
  }

  form {
    margin-top: var(--space-2);
  }

  fieldset {
    margin: 0;
    padding: 0;
    border: 0;
  }

  legend {
    padding: 0;
    font-weight: var(--font-weight-semibold);
  }

  .entry {
    display: grid;
    gap: var(--space-1);
    min-width: 0;
  }

  .server {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 6em;
    gap: var(--space-2);
  }

  .events {
    display: flex;
    flex-wrap: wrap;
    gap: 0 var(--space-3);
  }

  .events label {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    min-height: var(--button-size-touch);
    cursor: pointer;
  }

  .events input {
    width: 18px;
    height: 18px;
    margin: 0;
    accent-color: var(--color-fill-brand);
  }
</style>
