<script lang="ts">
  // How far something is: a share of it when that is known, or only that it goes on.
  import type { Progress } from '$lib/api'

  let {
    progress,
    label,
  }: {
    progress: Progress
    /** What it is called while it has no message. */
    label?: string
  } = $props()

  const id = $props.id()
  const percent = $derived(
    progress.current !== null && progress.total ? (100 * progress.current) / progress.total : progress.percent,
  )
</script>

<div class="space-y-1">
  <div class="flex justify-between gap-3 text-sm">
    <span {id} class="min-w-0 truncate">{progress.message}</span>
    <span class="shrink-0 text-muted-foreground tabular-nums">
      {progress.current !== null && progress.total
        ? `${progress.current}/${progress.total}`
        : percent !== null
          ? `${percent.toFixed(0)}%`
          : ''}
    </span>
  </div>
  <div
    class="h-2 overflow-hidden rounded-full bg-muted"
    role="progressbar"
    aria-labelledby={progress.message ? id : undefined}
    aria-label={progress.message ? undefined : label}
    aria-valuemin="0"
    aria-valuemax="100"
    aria-valuenow={percent === null ? undefined : Math.round(percent)}
  >
    {#if percent !== null}
      <div class="h-full bg-primary transition-[width]" style:width="{percent}%"></div>
    {:else}
      <div class="progress-unknown h-full bg-primary/60"></div>
    {/if}
  </div>
</div>
