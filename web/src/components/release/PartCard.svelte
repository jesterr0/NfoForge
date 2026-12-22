<script lang="ts">
  // One part of a release: its name, one line of what it is now, and its state. It opens by itself when it needs the
  // person, and stays as they left it once they have opened, folded or used it.
  import ChevronRightIcon from '@lucide/svelte/icons/chevron-right'
  import CircleAlertIcon from '@lucide/svelte/icons/circle-alert'
  import CircleCheckIcon from '@lucide/svelte/icons/circle-check'
  import CircleDashedIcon from '@lucide/svelte/icons/circle-dashed'
  import CircleHelpIcon from '@lucide/svelte/icons/circle-help'
  import LoaderIcon from '@lucide/svelte/icons/loader-circle'
  import type { Component, Snippet } from 'svelte'
  import type { PartState } from '$lib/api'

  let {
    title,
    states,
    summary = '',
    warning = '',
    attention = false,
    children,
  }: {
    title: string
    /** The state of each part of the draft this card shows. */
    states: PartState[]
    summary?: string
    /** Something to look at though it is ready: shown in place of "Ready". */
    warning?: string
    /** Open it, though nothing is asked. */
    attention?: boolean
    children: Snippet
  } = $props()

  const now = $derived(
    (['needs_input', 'error', 'working', 'stale'] as const).find((s) => states.includes(s)) ?? 'ready',
  )
  const LOOKS: Record<PartState, { word: string; icon: Component; tone: string }> = {
    needs_input: { word: 'Needs you', icon: CircleHelpIcon, tone: 'text-warning' },
    error: { word: 'Problem', icon: CircleAlertIcon, tone: 'text-destructive' },
    working: { word: 'Working', icon: LoaderIcon, tone: 'text-info' },
    stale: { word: 'Waiting', icon: CircleDashedIcon, tone: 'text-muted-foreground' },
    ready: { word: 'Ready', icon: CircleCheckIcon, tone: 'text-success' },
  }
  const look = $derived(
    now === 'ready' && warning ? { word: warning, icon: CircleAlertIcon, tone: 'text-warning' } : LOOKS[now],
  )

  let byHand = $state<boolean | null>(null)
  const asks = $derived(now === 'needs_input' || now === 'error')
  const open = $derived(byHand ?? (asks || attention))
  // a new question opens it again, also after it was folded
  let asked = false
  $effect(() => {
    if (asks && !asked) byHand = null
    asked = asks
  })
</script>

<section class={['rounded-lg border bg-card', asks && 'border-2 border-primary/60']}>
  <!-- not <details>: a heading in a <summary> is lost to some screen readers -->
  <h3>
    <button
      type="button"
      class="flex w-full items-center gap-2 rounded-lg px-4 py-3 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
      aria-expanded={open}
      onclick={() => (byHand = !open)}
    >
      <ChevronRightIcon class={['size-4 shrink-0 transition-transform', open && 'rotate-90']} />
      <span class="shrink-0 font-semibold">{title}</span>
      <span class="min-w-0 flex-1 truncate text-muted-foreground">{summary}</span>
      <span class={['flex shrink-0 items-center gap-1.5 text-xs font-medium', look.tone]}>
        <look.icon class={['size-4', now === 'working' && 'animate-spin']} />{look.word}
      </span>
    </button>
  </h3>
  <!-- until-found: the browser's own find still finds what is folded away -->
  <div hidden={open ? false : 'until-found'} onbeforematch={() => (byHand = true)}>
    <div class="space-y-4 border-t p-4" onfocusin={() => (byHand = true)}>{@render children()}</div>
  </div>
</section>
