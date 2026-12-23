<script lang="ts">
  // One of the three sections of a release's page. What is in it is divided by lines: `Fold`s, and blocks that are
  // always open.
  import CircleAlertIcon from '@lucide/svelte/icons/circle-alert'
  import type { Snippet } from 'svelte'

  let {
    id,
    title,
    warning = '',
    children,
  }: {
    /** Its heading's, to `jump` to. */
    id: string
    title: string
    /** Something in it to look at. */
    warning?: string
    children: Snippet
  } = $props()
</script>

<section class="rounded-lg border bg-card" aria-labelledby={id}>
  <div class="flex flex-wrap items-center gap-x-3 border-b px-4 py-3">
    <h3
      {id}
      tabindex="-1"
      class="rounded-sm text-base font-semibold outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
    >
      {title}
    </h3>
    {#if warning}
      <span class="ml-auto flex items-center gap-1.5 text-xs font-medium text-warning">
        <CircleAlertIcon class="size-4" />{warning}
      </span>
    {/if}
  </div>
  <div class="divide-y">{@render children()}</div>
</section>
