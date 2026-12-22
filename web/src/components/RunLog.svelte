<script lang="ts">
  // A run's log, following its end unless it was scrolled away from there.
  import type { RunEvent } from '$lib/api'

  let { events }: { events: RunEvent[] } = $props()

  let log = $state<HTMLOListElement>()

  const lines = $derived(
    events.flatMap((event) => {
      const line = (text: string, tone = '') => [{ seq: event.seq, text, tone }]
      switch (event.kind) {
        case 'stage_started':
          return line(`== ${String(event.stage).replaceAll('_', ' ')} ==`, 'font-semibold')
        case 'log': {
          const level = String(event.level)
          const tone = level === 'error' ? 'text-destructive' : level === 'warning' ? 'text-warning' : ''
          return line(`${tone ? `${level}: ` : ''}${event.message}`, tone)
        }
        case 'question':
          return line(`Asked: ${event.decision}`, 'text-primary')
        case 'answered':
          return line(`${event.decision}: ${event.given}`, 'text-muted-foreground')
        case 'job_state':
          return line(`Job ${event.state}${event.detail ? `: ${event.detail}` : ''}`, 'text-muted-foreground')
        default:
          return []
      }
    }),
  )

  let atEnd = true
  $effect.pre(() => {
    void lines.length
    atEnd = !log || log.scrollHeight - log.scrollTop - log.clientHeight < 40
  })
  $effect(() => {
    void lines.length
    if (atEnd && log) log.scrollTop = log.scrollHeight
  })
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex (it scrolls, so it has to be reachable) -->
<ol
  bind:this={log}
  class="max-h-72 overflow-y-auto rounded-md border bg-muted/30 p-3 font-mono text-xs"
  aria-label="Log"
  tabindex="0"
>
  {#each lines as line (line.seq)}
    <li class={['break-words whitespace-pre-wrap', line.tone]}>{line.text}</li>
  {:else}
    <li class="text-muted-foreground">Nothing yet.</li>
  {/each}
</ol>
