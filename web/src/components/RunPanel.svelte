<script lang="ts">
  // One run as it goes: its stages, progress and log, the question it is waiting on, and how it ended. The run lives in
  // the server, so this page can be closed and opened again; it picks the run up where it is.
  import CheckIcon from '@lucide/svelte/icons/check'
  import CircleIcon from '@lucide/svelte/icons/circle'
  import LoaderIcon from '@lucide/svelte/icons/loader-circle'
  import * as Card from '$lib/components/ui/card'
  import { Button } from '$lib/components/ui/button'
  import { api, followRun, type RunEvent, type RunView } from '$lib/api'
  import { router } from '$lib/router.svelte'
  import CancelRun from './CancelRun.svelte'
  import ProgressBar from './ProgressBar.svelte'
  import QuestionForm from './QuestionForm.svelte'
  import RunLog from './RunLog.svelte'

  let { id, onnew }: { id: string; onnew: () => void } = $props()

  const STAGES = ['input', 'search', 'series_match', 'rename', 'screenshots', 'trackers', 'pre_upload', 'process']

  let view = $state<RunView | null>(null)
  let events = $state.raw<RunEvent[]>([])
  let lost = $state(false)
  let stopping = $state(false)

  $effect(() => {
    events = []
    view = null
    return followRun(
      id,
      (next) => {
        lost = false
        const seen = events.at(-1)?.seq ?? 0
        const added = next.events.filter((event) => event.seq > seen)
        // most views only bring progress
        if (added.length) events = [...events, ...added]
        view = next
      },
      () => (lost = true),
      // the server keeps its runs only until it stops
      () => router.gone('upload', 'That upload is not there any more. NfoForge was restarted since.'),
    )
  })

  // each stage: done, running, or not reached
  let stages = $derived.by(() => {
    const state: Record<string, 'done' | 'running' | ''> = Object.fromEntries(STAGES.map((s) => [s, '']))
    for (const event of events) {
      const stage = String(event.stage ?? '')
      if (event.kind === 'stage_started') {
        for (const s of STAGES) if (state[s] === 'running') state[s] = 'done'
        state[stage] = 'running'
      } else if (event.kind === 'stage_finished') state[stage] = 'done'
    }
    if (view?.state === 'ended') for (const s of STAGES) if (state[s] === 'running') state[s] = 'done'
    return state
  })

  async function answer(value: unknown) {
    if (!view?.question) return
    const next = await api.answer(id, view.question.id, value)
    // the stream may be past this reply already, at the end of the run even
    if (view && next.seq > view.seq) view = { ...next, events: [] }
  }

  async function stop() {
    stopping = true
    try {
      await api.stop(id)
    } finally {
      stopping = false
    }
  }

  const cancelling = $derived(Boolean(view?.cancelled))
  const ended = $derived(view?.state === 'ended')
  const outcome = $derived(view?.outcome ?? null)
  const outcomeClass: Record<string, string> = {
    complete: 'text-success',
    failed: 'text-destructive',
    waiting_for_input: 'text-warning',
  }
</script>

<Card.Root>
  <Card.Header>
    <Card.Title class="break-all">{view?.title ?? 'Run'}</Card.Title>
    <Card.Description>
      {#if !view}Connecting…
      {:else if cancelling && view.state !== 'ended'}Cancelling
      {:else if view.state === 'waiting'}Waiting for your answer
      {:else if view.state === 'stopping'}Stopping at the next question
      {:else if view.state === 'running'}Working
      {:else}Ended{/if}
      {#if lost}<span class="text-warning"> · reconnecting to the server…</span>{/if}
    </Card.Description>
  </Card.Header>
  <Card.Content class="space-y-4">
    <ol class="flex flex-wrap gap-x-4 gap-y-1 text-sm" aria-label="Stages">
      {#each STAGES as stage (stage)}
        <li
          class={[
            'flex items-center gap-1.5',
            stages[stage] === 'running' && 'font-semibold',
            stages[stage] === 'done' && 'text-success',
            !stages[stage] && 'text-muted-foreground',
          ]}
        >
          {#if stages[stage] === 'done'}<CheckIcon class="size-3.5" />{:else if stages[stage] === 'running'}<LoaderIcon
              class="size-3.5 animate-spin"
            />{:else}<CircleIcon class="size-3" />{/if}
          {stage.replaceAll('_', ' ')}
        </li>
      {/each}
    </ol>

    {#if view?.progress}<ProgressBar progress={view.progress} />{/if}
    <RunLog {events} />

    {#if view?.question}
      <div class="rounded-lg border-2 border-primary/50 p-4">
        {#key view.question.id}
          <QuestionForm question={view.question} onanswer={answer} onstop={stop} stopLabel="Stop and save the job" />
        {/key}
      </div>
    {/if}

    {#if ended && outcome}
      <div class="space-y-2 rounded-lg border p-4">
        <p class={['font-semibold', outcomeClass[outcome.state] ?? '']}>
          {outcome.state === 'complete' ? 'Finished' : outcome.state.replaceAll('_', ' ')}
        </p>
        {#if Object.keys(outcome.trackers).length}
          <ul class="space-y-0.5">
            {#each Object.entries(outcome.trackers) as [tracker, result] (tracker)}
              <li>
                {tracker}:
                <span
                  class={result === 'uploaded'
                    ? 'text-success'
                    : result === 'skipped'
                      ? 'text-muted-foreground'
                      : 'text-destructive'}
                >
                  {result}
                </span>
              </li>
            {/each}
          </ul>
        {/if}
        {#if outcome.error}<p class="whitespace-pre-wrap text-destructive">{outcome.error}</p>{/if}
        {#if outcome.job}
          <p>
            {outcome.decision ? 'Saved, stopped at its question:' : 'Saved as job'}
            <a class="font-mono text-primary hover:underline" href={router.href('releases', outcome.job)}>
              {outcome.job}
            </a>
            {#if outcome.decision}<span class="text-muted-foreground">(answer it there to carry on)</span>{/if}
          </p>
        {/if}
      </div>
    {/if}

    <div class="flex flex-wrap gap-2">
      {#if ended}
        <Button onclick={onnew}>Start another upload</Button>
      {:else if view}
        {#if !view.question && view.state !== 'stopping'}
          <Button variant="outline" disabled={stopping} onclick={stop}>Stop at the next question</Button>
        {/if}
        <CancelRun {id} cancelled={cancelling} />
      {/if}
    </div>
  </Card.Content>
</Card.Root>
