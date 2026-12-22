<script lang="ts">
  // The foot of the side menu: the run going on, a click from its page, and whether the server still answers.
  import CircleHelpIcon from '@lucide/svelte/icons/circle-help'
  import LoaderIcon from '@lucide/svelte/icons/loader-circle'
  import { router } from '$lib/router.svelte'
  import { runs } from '$lib/runs.svelte'
  import Tip from './Tip.svelte'

  let { compact = false }: { compact?: boolean } = $props()

  const run = $derived(runs.current)
  const doing = $derived(
    !run
      ? ''
      : run.state === 'waiting'
        ? 'Has a question for you'
        : run.state === 'stopping'
          ? 'Stopping'
          : (run.progress?.message ?? 'Working'),
  )
</script>

<div
  class={['shrink-0 space-y-2 border-t py-2.5 text-xs text-muted-foreground', compact ? 'px-1 text-center' : 'px-4']}
>
  {#if run}
    <Tip side="right" class="grid grid-cols-1" text={compact ? `${run.title}: ${doing}` : undefined}>
      <a
        href={router.href('upload', run.id)}
        class={['block rounded-sm hover:underline', run.state === 'waiting' ? 'text-warning' : 'text-info']}
        aria-label={compact ? `${run.title}: ${doing}` : undefined}
      >
        <span class={['flex items-center gap-1.5', compact && 'justify-center']}>
          {#if run.state === 'waiting'}<CircleHelpIcon class="size-3.5 shrink-0" />{:else}<LoaderIcon
              class="size-3.5 shrink-0 animate-spin"
            />{/if}
          {#if !compact}<span class="truncate font-medium">{run.title}</span>{/if}
        </span>
      </a>
    </Tip>
    {#if !compact}
      <div class="truncate">{doing}</div>
      {#if runs.percent !== null}
        <div class="h-1.5 overflow-hidden rounded bg-muted">
          <div class="h-full bg-info transition-[width]" style:width="{runs.percent}%"></div>
        </div>
      {/if}
    {/if}
  {/if}
  <Tip side="right" text={compact ? (runs.connected ? 'Connected' : 'Reconnecting…') : undefined}>
    <span class={runs.connected ? 'text-success' : 'text-destructive'} role="status">
      ●{#if compact}<span class="sr-only">{runs.connected ? 'connected' : 'reconnecting'}</span>
      {:else}{runs.connected ? (run ? ' connected' : ' connected, idle') : ' reconnecting…'}{/if}
    </span>
  </Tip>
</div>
