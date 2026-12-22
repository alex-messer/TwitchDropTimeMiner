<script lang="ts">
  /** The id of the image, and its size in pixels. It's decoration, the name is always shown. */
  const { id, width, height }: { id: string; width: number; height: number } = $props();
  let failedId = $state('');
</script>

<!-- an image that can't be loaded leaves an empty box, so that nothing moves -->
<img
  class={{ failed: failedId === id }}
  src="/api/images/{id}"
  alt=""
  {width}
  {height}
  loading="lazy"
  decoding="async"
  onerror={() => (failedId = id)}
/>

<style>
  img {
    flex: none;
    border-radius: 8px;
    background: var(--raised);
    object-fit: cover;
  }

  .failed {
    visibility: hidden;
  }
</style>
