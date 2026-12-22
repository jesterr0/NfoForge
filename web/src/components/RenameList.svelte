<script lang="ts">
  // Files and folders, by the name they have and the one they get.
  import type { Rename } from '$lib/api'

  let { renames, labelledby }: { renames: Rename[]; labelledby: string } = $props()
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex (a long list scrolls, so it has to be reachable) -->
<ul class="max-h-48 space-y-2 overflow-y-auto" aria-labelledby={labelledby} tabindex="0">
  {#each renames as item, i (i)}
    <li class="font-mono text-xs wrap-anywhere">
      <span class="text-muted-foreground">{item.from}</span>
      <span aria-hidden="true">→</span><span class="sr-only">becomes</span>
      {item.to}
    </li>
  {/each}
</ul>
