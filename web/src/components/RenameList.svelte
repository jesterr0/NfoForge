<script lang="ts">
  // Files and folders by the name they get, with their current one under it. A long list scrolls, until all of it is
  // asked for.
  import { Button } from '$lib/components/ui/button'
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

  const count = $derived(renames.length + kept.length)
  let list = $state<HTMLElement>()
  let all = $state(false)
  let height = $state(0)
  /** It does not fit, so there is something to show. */
  const long = $derived(all || (count > 1 && height > 0 && (list?.scrollHeight ?? 0) > height + 1))
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex (a long list scrolls, so it has to be reachable) -->
<ul
  bind:this={list}
  bind:clientHeight={height}
  class={['space-y-2 font-mono', !all && 'more-below max-h-80 overflow-y-auto']}
  aria-labelledby={labelledby}
  tabindex="0"
>
  {#each renames as item, i (i)}
    <li class="wrap-anywhere">
      <span class="block text-sm">{item.to}</span>
      <span class="block text-xs text-muted-foreground"><span class="font-sans">current name:</span> {item.from}</span>
    </li>
  {/each}
  {#each kept as name, i (i)}<li class="text-sm wrap-anywhere">{name}</li>{/each}
</ul>
{#if long}
  <Button class="mt-1.5" size="sm" variant="outline" aria-expanded={all} onclick={() => (all = !all)}>
    {all ? 'Show fewer names' : `Show all ${count} names`}
  </Button>
{/if}
