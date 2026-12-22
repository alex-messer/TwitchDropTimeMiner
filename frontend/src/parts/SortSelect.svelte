<script lang="ts" generics="Key extends string">
  let {
    label,
    options,
    value = $bindable(),
  }: { label: string; options: Record<string, string>; value: Key } = $props();
</script>

<select class="field" aria-label={label} title={label} bind:value>
  {#each Object.entries(options) as [key, text] (key)}
    <option value={key}>{key === '' ? text : `${label}: ${text}`}</option>
  {/each}
</select>
