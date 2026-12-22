<script lang="ts">
  // The releases a tracker already has that may be this one.
  import type { Dupe } from '$lib/api'

  let { dupes }: { dupes: Dupe[] } = $props()

  // only a real page: the address comes from a tracker's reply
  const web = (url: string) => /^https?:\/\//i.test(url)
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex (a long list scrolls, so it has to be reachable) -->
<ul class="max-h-48 space-y-1 overflow-y-auto text-sm" aria-label="What it already has" tabindex="0">
  {#each dupes as dupe, i (i)}
    <li class="wrap-anywhere">
      {#if web(dupe.url)}
        <a class="text-primary hover:underline" href={dupe.url} target="_blank" rel="noopener noreferrer">
          {dupe.name}
        </a>
      {:else}{dupe.name}{/if}
    </li>
  {/each}
</ul>
