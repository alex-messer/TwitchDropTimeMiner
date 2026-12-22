<script lang="ts" module>
  const PATHS = {
    overview: 'M4 13h6V4H4zM14 20h6v-9h-6zM4 20h6v-3H4zM14 7h6V4h-6z',
    campaigns: 'M4 10h16v10H4zM3 6h18v4H3zM12 6v14M12 6c-2 0-5-.5-5-2.5S11 2 12 6c1-4 5-4.5 5-2.5S14 6 12 6',
    channels: 'M3 5h18v12H3zM8 21h8M10.5 8.5v5l4-2.5z',
    followers: 'M12 20s-8-4.7-8-10.5A4.5 4.5 0 0 1 12 7a4.5 4.5 0 0 1 8 2.5C20 15.3 12 20 12 20z',
    settings: 'M4 7h9M17 7h3M4 17h3M11 17h9M13 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0M7 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
    diagnostics: 'M3 12h4l3-8 4 16 3-8h4',
    help: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .8-1 1.7M12 16.5v.1',
    minimize: 'M5 19h14M12 4v10M8 10l4 4 4-4',
    quit: 'M12 3v9M6.5 7a8 8 0 1 0 11 0',
    up: 'M6 15l6-6 6 6',
    down: 'M6 9l6 6 6-6',
    remove: 'M6 6l12 12M18 6L6 18',
    refresh: 'M20 11a8 8 0 0 0-14.3-4L4 9M4 4v5h5M4 13a8 8 0 0 0 14.3 4l1.7-2M20 20v-5h-5',
    external: 'M14 4h6v6M20 4l-9 9M18 14v6H4V6h6',
  } as const;

  export type IconName = keyof typeof PATHS;
</script>

<script lang="ts">
  const { name }: { name: IconName } = $props();
</script>

<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
  <path d={PATHS[name]} />
</svg>

<style>
  svg {
    flex: none;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.8;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
</style>
