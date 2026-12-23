<script lang="ts">
  // A line of a section that opens: what it is, what it holds now, and whether that was set by hand. It opens by itself
  // when there is something to look at, and stays as the person left it once they have opened, folded or used it.
  import ChevronRightIcon from '@lucide/svelte/icons/chevron-right'
  import CircleAlertIcon from '@lucide/svelte/icons/circle-alert'
  import type { Snippet } from 'svelte'

  let {
    id,
    title,
    summary = '',
    given = false,
    warning = '',
    attention = false,
    dim = false,
    children,
  }: {
    /** Its button's, to `jump` to. */
    id?: string
    title: string
    summary?: string
    /** Something in it was set by hand. */
    given?: boolean
    /** Something in it to look at. */
    warning?: string
    /** Open it by itself. */
    attention?: boolean
    /** What it holds is being worked out again. */
    dim?: boolean
    children: Snippet
  } = $props()

  const uid = $props.id()
  let byHand = $state<boolean | null>(null)
  const open = $derived(byHand ?? attention)
</script>

<div role="group" aria-labelledby="{uid}-title">
  <!-- not <details>: a heading in a <summary> is lost to some screen readers -->
  <h4>
    <button
      {id}
      type="button"
      class="flex w-full items-center gap-2 px-4 py-2.5 text-left outline-none hover:bg-accent/50 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset"
      aria-expanded={open}
      onclick={() => (byHand = !open)}
    >
      <ChevronRightIcon class={['size-4 shrink-0 transition-transform', open && 'rotate-90']} />
      <span id="{uid}-title" class="shrink-0 font-medium">{title}</span>
      <span class="min-w-0 flex-1 truncate text-muted-foreground">{summary}</span>
      {#if warning}
        <span class="flex shrink-0 items-center gap-1.5 text-xs font-medium text-warning">
          <CircleAlertIcon class="size-4" />{warning}
        </span>
      {:else if given}<span class="shrink-0 text-xs text-muted-foreground">set by you</span>{/if}
    </button>
  </h4>
  <!-- until-found: the browser's own find still finds what is folded away -->
  <div hidden={open ? false : 'until-found'} onbeforematch={() => (byHand = true)}>
    <div class={['space-y-4 px-4 pt-1 pb-4', dim && 'dimmed']} onfocusin={() => (byHand = true)}>
      {@render children()}
    </div>
  </div>
</div>
