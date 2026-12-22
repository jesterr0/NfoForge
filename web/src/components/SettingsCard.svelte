<script lang="ts">
  // A block of settings on a surface of its own, under a heading.
  import type { Snippet } from 'svelte'

  let {
    title,
    note,
    actions,
    flush = false,
    fill = false,
    children,
  }: {
    title: string
    note?: string | Snippet
    /** Buttons at the heading's end. */
    actions?: Snippet
    /** The content brings its own padding: rows that run edge to edge. */
    flush?: boolean
    /** As tall as what it is in, which leaves no room for the heading. */
    fill?: boolean
    children: Snippet
  } = $props()

  const id = $props.id()
</script>

<section
  class={['overflow-clip bg-card', fill ? 'flex h-full flex-col' : 'rounded-lg border']}
  aria-labelledby={fill ? undefined : id}
  aria-label={fill ? title : undefined}
>
  <header hidden={fill} class="flex flex-wrap items-center gap-x-4 gap-y-2 border-b bg-muted/50 px-4 py-2.5">
    <div class="min-w-0 flex-1 basis-60">
      <h3 {id} class="font-medium">{title}</h3>
      {#if note}
        <p class="mt-0.5 text-xs text-muted-foreground">
          {#if typeof note === 'string'}{note}{:else}{@render note()}{/if}
        </p>
      {/if}
    </div>
    {#if actions}<div class="flex flex-wrap gap-2">{@render actions()}</div>{/if}
  </header>
  <div class={[!flush && 'p-4', fill && 'flex min-h-0 flex-1 flex-col']}>{@render children()}</div>
</section>
