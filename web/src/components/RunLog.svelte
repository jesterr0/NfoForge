<script lang="ts">
  // A run's log: always open, and following its end unless it was scrolled away from there.
  import ArrowDownIcon from '@lucide/svelte/icons/arrow-down'
  import CircleAlertIcon from '@lucide/svelte/icons/circle-alert'
  import CircleCheckIcon from '@lucide/svelte/icons/circle-check'
  import CopyIcon from '@lucide/svelte/icons/copy'
  import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert'
  import { Button } from '$lib/components/ui/button'
  import type { RunEvent } from '$lib/api'

  let { events }: { events: RunEvent[] } = $props()

  type Tone = 'title' | 'quiet' | 'asks' | 'success' | 'warning' | 'error' | ''
  type Line = { seq: number; time: string; text: string; tone: Tone; more: string }

  const TONES: Record<Tone, string> = {
    title: 'pt-3 font-sans text-sm font-semibold first:pt-0',
    quiet: 'text-muted-foreground',
    asks: 'text-primary',
    success: 'text-success',
    warning: 'text-warning',
    error: 'text-destructive',
    '': '',
  }
  /** The marks the server puts in front of a status. */
  const MARK = /(^|: )([\p{Extended_Pictographic}↻])\uFE0F?\s*/u
  const MARKS: Record<string, Tone> = { '✅': 'success', '⚠': 'warning', '❌': 'error' }

  const clock = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1).replaceAll('_', ' ')

  function written(message: string, level: string): Pick<Line, 'text' | 'tone' | 'more'> {
    const tone: Tone = level === 'error' || level === 'warning' ? level : ''
    // of a traceback, what went wrong is its last line
    const trace = /^(.*?)Traceback \(most recent call last\):/.exec(message)
    if (trace) return { text: trace[1] + message.trimEnd().split('\n').at(-1), tone, more: message }
    const mark = MARK.exec(message)?.[2] ?? ''
    const text = message.replace(MARK, '$1')
    // "🌐 Trackers:" is over what comes after it
    if (mark && !message.includes('\n') && text.endsWith(':'))
      return { text: text.slice(0, -1), tone: 'title', more: '' }
    return { text, tone: tone || (MARKS[mark] ?? ''), more: '' }
  }

  function read(event: RunEvent): Pick<Line, 'text' | 'tone' | 'more'> | null {
    switch (event.kind) {
      case 'stage_started':
        return { text: sentence(String(event.stage)), tone: 'title', more: '' }
      case 'log':
        return written(String(event.message), String(event.level))
      case 'question':
        return { text: `Asked: ${event.decision}`, tone: 'asks', more: '' }
      case 'answered':
        return { text: `${event.decision}: ${event.given}`, tone: 'quiet', more: '' }
      case 'job_state':
        return { text: `Job ${event.state}${event.detail ? `: ${event.detail}` : ''}`, tone: 'quiet', more: '' }
      default:
        return null
    }
  }

  const lines = $derived(
    events.flatMap((event): Line[] => {
      const line = read(event)
      return line ? [{ seq: event.seq, time: event.at ? clock.format(new Date(String(event.at))) : '', ...line }] : []
    }),
  )

  let log = $state<HTMLOListElement>()
  let following = $state(true)
  /** Where following last left it. */
  let left = 0
  function toEnd() {
    if (!log) return
    log.scrollTo({ top: log.scrollHeight })
    left = log.scrollTop
  }
  const atEnd = (list: HTMLElement) => list.scrollHeight - list.scrollTop - list.clientHeight < 40
  // The browser tells of a scroll a moment later. A line that comes in between must not undo it.
  $effect.pre(() => {
    void lines
    if (log && log.scrollTop < left && !atEnd(log)) following = false
  })
  $effect(() => {
    void lines
    if (following) toEnd()
  })

  let said = $state('')
  async function copy() {
    const text = lines.map((line) =>
      [line.time, ['warning', 'error'].includes(line.tone) && `${line.tone}:`, line.more || line.text]
        .filter(Boolean)
        .join(' '),
    )
    try {
      await navigator.clipboard.writeText(text.join('\n'))
      said = 'Copied'
    } catch {
      // over plain HTTP from another device there is no clipboard
      if (log) getSelection()?.selectAllChildren(log)
      said = 'Selected, press Ctrl+C'
    }
    setTimeout(() => (said = ''), 4000)
  }
</script>

<div class="well overflow-clip rounded-md border">
  <div class="flex min-h-10 items-center gap-2 border-b py-1 pr-1.5 pl-3">
    <p class="flex-1 text-sm font-medium">Log</p>
    <span class="text-xs text-muted-foreground" role="status">{said}</span>
    {#if !following}
      <Button
        variant="ghost"
        size="sm"
        onclick={() => {
          following = true
          toEnd()
          // this button goes away
          log?.focus({ preventScroll: true })
        }}
      >
        <ArrowDownIcon />Latest
      </Button>
    {/if}
    <Button variant="ghost" size="sm" aria-label="Copy the log" disabled={!lines.length} onclick={copy}>
      <CopyIcon />Copy
    </Button>
  </div>
  <!-- svelte-ignore a11y_no_noninteractive_tabindex (it scrolls, so it has to be reachable) -->
  <ol
    bind:this={log}
    class="h-80 space-y-1 overflow-y-auto p-3 font-mono text-xs leading-5 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset"
    aria-label="Log"
    tabindex="0"
    onscroll={(e) => {
      following = atEnd(e.currentTarget)
    }}
  >
    {#each lines as line (line.seq)}
      <li class={['flex gap-3', TONES[line.tone]]}>
        {#if line.tone !== 'title'}
          <time class="shrink-0 text-muted-foreground tabular-nums">{line.time}</time>
        {/if}
        <div class="min-w-0 flex-1 wrap-anywhere whitespace-pre-wrap">
          {#if line.tone === 'error'}<CircleAlertIcon class="mr-1.5 inline size-3.5" aria-hidden="true" /><span
              class="sr-only"
            >
              Error:
            </span>{:else if line.tone === 'warning'}<TriangleAlertIcon
              class="mr-1.5 inline size-3.5"
              aria-hidden="true"
            /><span class="sr-only">Warning: </span>{:else if line.tone === 'success'}<CircleCheckIcon
              class="mr-1.5 inline size-3.5"
              aria-hidden="true"
            />{/if}{line.text}
          {#if line.more}
            <details class="text-muted-foreground">
              <summary class="cursor-pointer">Details</summary>
              <div>{line.more}</div>
            </details>
          {/if}
        </div>
      </li>
    {:else}
      <li class="text-muted-foreground">Nothing yet.</li>
    {/each}
  </ol>
</div>
