<script lang="ts">
  import { connection } from '../lib/connection.svelte';
  import { moved } from '../lib/lists';
  import type { Store } from '../lib/store.svelte';
  import Icon from './Icon.svelte';

  const { store, name }: { store: Store; name: 'priority' | 'exclude' } = $props();
  const isOrdered = $derived(name === 'priority');
  const games = $derived(store.settings[name]);
  const title = $derived(store.label(`gui.settings.${name}`));
  const suggestions = $derived(store.values.games.filter((game) => !games.includes(game)));
  let input = $state('');
  let dragged: number | null = $state(null);

  function save(value: string[]): Promise<boolean> {
    return connection.send({ name: 'set_setting', key: name, value });
  }

  async function add(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    const game = input.trim();
    if (game !== '' && (games.includes(game) || (await save([...games, game])))) input = '';
  }

  function drop(event: DragEvent, target: number): void {
    event.preventDefault();
    if (dragged !== null && dragged !== target) void save(moved(games, dragged, target));
    dragged = null;
  }
</script>

<section class="card" aria-labelledby="{name}-title">
  <h2 id="{name}-title">{title}</h2>
  {#if isOrdered}
    <p class="muted small">{store.text('gui.web.drag_hint')}</p>
  {/if}
  <form onsubmit={add}>
    <input
      class="field"
      list="{name}-games"
      placeholder={store.text('gui.settings.game_name')}
      aria-label="{title}: {store.text('gui.settings.game_name')}"
      bind:value={input}
    />
    <datalist id="{name}-games">
      {#each suggestions as game (game)}<option value={game}></option>{/each}
    </datalist>
    <button class="button">{store.text('gui.web.add')}</button>
  </form>
  <ol>
    {#each games as game, index (game)}
      <li
        class={{ dragged: dragged === index }}
        draggable={isOrdered}
        ondragstart={(event) => {
          dragged = index;
          event.dataTransfer?.setData('text/plain', game);
        }}
        ondragover={(event) => dragged !== null && event.preventDefault()}
        ondrop={(event) => drop(event, index)}
        ondragend={() => (dragged = null)}
      >
        {#if isOrdered}<span class="muted numbers">{index + 1}</span>{/if}
        <span class="game">{game}</span>
        {#if isOrdered}
          <button
            type="button"
            class="button icon"
            disabled={index === 0}
            aria-label={store.text('gui.web.move_up', { game })}
            onclick={() => save(moved(games, index, index - 1))}
          >
            <Icon name="up" />
          </button>
          <button
            type="button"
            class="button icon"
            disabled={index === games.length - 1}
            aria-label={store.text('gui.web.move_down', { game })}
            onclick={() => save(moved(games, index, index + 1))}
          >
            <Icon name="down" />
          </button>
        {/if}
        <button
          type="button"
          class="button icon"
          aria-label={store.text('gui.web.remove', { game })}
          onclick={() => save(games.filter((other) => other !== game))}
        >
          <Icon name="remove" />
        </button>
      </li>
    {/each}
  </ol>
</section>

<style>
  section {
    display: grid;
    gap: var(--space-2);
    align-content: start;
  }

  .small {
    font-size: var(--font-size-5);
  }

  form {
    display: flex;
    gap: var(--space-2);
  }

  .field {
    flex: 1;
  }

  li {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    padding: var(--space-1) 0;
    border-top: 1px solid var(--color-border-base);
  }

  li[draggable='true'] {
    cursor: grab;
  }

  .dragged {
    opacity: 0.5;
  }

  .game {
    flex: 1;
    min-width: 0;
  }

  li .button {
    border-color: transparent;
    background: none;
  }
</style>
