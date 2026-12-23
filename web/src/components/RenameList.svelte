<script lang="ts">
  // Files and folders by the name they get, with the one they have under it.
  import type { Rename } from '$lib/api'

  let {
    renames,
    kept = [],
    labelledby,
  }: {
    renames: Rename[]
    /** Those that stay as they are. */
    kept?: string[]
    labelledby: string
  } = $props()
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex (a long list scrolls, so it has to be reachable) -->
<ul class="max-h-80 space-y-2 overflow-y-auto font-mono" aria-labelledby={labelledby} tabindex="0">
  {#each renames as item, i (i)}
    <li class="wrap-anywhere">
      <span class="block text-sm">{item.to}</span>
      <span class="block text-xs text-muted-foreground"><span class="font-sans">now</span> {item.from}</span>
    </li>
  {/each}
  {#each kept as name, i (i)}<li class="text-sm wrap-anywhere">{name}</li>{/each}
</ul>
