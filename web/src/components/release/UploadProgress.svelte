<script lang="ts">
  // The upload of a release as it goes: a row per tracker, with what is asked about one on its row.
  import CircleAlertIcon from '@lucide/svelte/icons/circle-alert'
  import CircleCheckIcon from '@lucide/svelte/icons/circle-check'
  import CircleDashedIcon from '@lucide/svelte/icons/circle-dashed'
  import CircleHelpIcon from '@lucide/svelte/icons/circle-help'
  import LoaderIcon from '@lucide/svelte/icons/loader-circle'
  import { Button } from '$lib/components/ui/button'
  import { api, followRun, type RunEvent, type RunView } from '$lib/api'
  import { router } from '$lib/router.svelte'
  import { runs } from '$lib/runs.svelte'
  import CancelRun from '../CancelRun.svelte'
  import ProgressBar from '../ProgressBar.svelte'
  import QuestionForm from '../QuestionForm.svelte'
  import MadeFiles from '../MadeFiles.svelte'
  import RunLog from '../RunLog.svelte'
  import NextRelease from './NextRelease.svelte'

  let {
    id,
    profile,
    release,
    titles = {},
  }: {
    id: string
    profile: string
    /** The release it uploads. */
    release: string
    /** What each tracker is sent it as, by the tracker's name. */
    titles?: Record<string, string>
  } = $props()

  let view = $state.raw<RunView | null>(null)
  let events = $state.raw<RunEvent[]>([])
  let lost = $state(false)

  $effect(() => {
    events = []
    view = null
    void runs.refresh()
    const stop = followRun(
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
    )
    return stop
  })

  const ENDINGS: Record<string, { word: string; tone: string }> = {
    uploaded: { word: 'Uploaded', tone: 'text-success' },
    injection_failed: { word: 'Uploaded, but not added to the torrent client', tone: 'text-warning' },
    skipped: { word: 'Skipped', tone: 'text-muted-foreground' },
    upload_failed: { word: 'Failed; nothing reached it', tone: 'text-destructive' },
    may_have_uploaded: { word: 'Failed, but it may have the release: check there', tone: 'text-destructive' },
    upload_disabled: { word: 'Torrent and NFO made, not uploaded', tone: 'text-muted-foreground' },
  }

  type Row = { name: string; label: string; status: string; outcome: string; folder: string }
  const rows = $derived.by(() => {
    const found = new Map<string, Row>()
    for (const event of events) {
      if (event.kind !== 'tracker') continue
      const [name, label] = [String(event.tracker), String(event.label)]
      const row = found.get(name) ?? { name, label, status: '', outcome: '', folder: '' }
      found.set(name, {
        ...row,
        // without the marks in front
        status: String(event.status || row.status).replace(/^[^\p{L}\p{N}]+/u, ''),
        outcome: String(event.outcome || row.outcome),
        folder: String(event.folder || row.folder),
      })
    }
    return [...found.values()]
  })

  const ended = $derived(view?.state === 'ended')
  const outcome = $derived(view?.outcome ?? null)
  const question = $derived(view?.question ?? null)
  /** The tracker a question is about: its id is "kind:TRACKER:number". */
  const about = $derived(question?.id.split(':')[1] ?? '')
  const onRow = $derived(rows.some((row) => row.name === about))
  const done = $derived(rows.filter((row) => ['uploaded', 'injection_failed'].includes(row.outcome)).length)

  const made = $derived(rows.filter((row) => row.outcome === 'upload_disabled').length)

  let next = $state(false)
  let stopError = $state('')
  let asking = $state(false)
  const cancelling = $derived(Boolean(view?.cancelled))
  const stopping = $derived(cancelling || asking || view?.state === 'stopping')
  async function stop() {
    asking = true
    stopError = ''
    try {
      await api.stop(id)
    } catch (err) {
      stopError = err instanceof Error ? err.message : String(err)
    } finally {
      asking = false
    }
  }

  async function answer(value: unknown) {
    if (!view?.question) return
    const next = await api.answer(id, view.question.id, value)
    if (view && next.seq > view.seq) view = { ...next, events: [] }
  }
</script>

{#snippet asked()}
  {#if question}
    <div class="rounded-lg border-2 border-primary/50 p-4">
      {#key question.id}<QuestionForm {question} hints={false} onanswer={answer} />{/key}
    </div>
  {/if}
{/snippet}

<section class="space-y-4 rounded-lg border bg-card p-4" aria-label="Upload">
  <p class="text-base font-semibold" role="status">
    {#if !view}Starting the upload
    {:else if question}The upload has a question
    {:else if !ended}{cancelling ? 'Cancelling' : stopping ? 'Stopping' : 'Uploading'}
    {:else if outcome?.state === 'complete' && made && !done}Files made for {made}
      {made === 1 ? 'tracker' : 'trackers'}, nothing uploaded
    {:else if outcome?.state === 'complete'}Uploaded to {done} {done === 1 ? 'tracker' : 'trackers'}
    {:else if view.cancelled}The upload was cancelled
    {:else}The upload failed{/if}
  </p>
  {#if lost}<p class="text-warning">Reconnecting to the server…</p>{/if}

  {#if rows.length}
    <ul class="well divide-y rounded-md border">
      {#each rows as row (row.name)}
        {const end = $derived(ENDINGS[row.outcome])}
        {const asks = $derived(question !== null && about === row.name)}
        <li class="space-y-3 p-3">
          <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span
              class={[
                'flex items-center gap-2 font-medium',
                end?.tone ?? (asks ? 'text-warning' : row.status && 'text-info'),
              ]}
            >
              {#if asks}<CircleHelpIcon class="size-4" />
              {:else if row.outcome === 'uploaded'}<CircleCheckIcon class="size-4" />
              {:else if end}<CircleAlertIcon class="size-4" />
              {:else if row.status && !ended}<LoaderIcon class="size-4 animate-spin" />
              {:else}<CircleDashedIcon class="size-4 text-muted-foreground" />{/if}
              <span class="text-foreground">{row.label}</span>
            </span>
            <span class={['text-sm', end?.tone ?? 'text-muted-foreground']}>
              {end?.word ?? (ended ? 'Not reached' : row.status || 'Waiting')}
            </span>
          </div>
          {#if titles[row.name] && ['uploaded', 'injection_failed', 'may_have_uploaded'].includes(row.outcome)}
            <p class="font-mono text-sm wrap-anywhere"><span class="sr-only">Title: </span>{titles[row.name]}</p>
          {/if}
          {#if row.folder}
            <p class="text-sm wrap-anywhere">
              <span class="text-muted-foreground">The files are in</span> <span class="font-mono">{row.folder}</span>
            </p>
          {/if}
          {#if asks}{@render asked()}{/if}
        </li>
      {/each}
    </ul>
  {/if}
  {#if !onRow}{@render asked()}{/if}

  {#if view?.progress}<ProgressBar progress={view.progress} />{/if}
  {#if view && !ended}
    <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
      <Button variant="outline" disabled={stopping} onclick={stop}>
        {stopping && !cancelling ? 'Stopping…' : 'Stop the upload'}
      </Button>
      <CancelRun {id} cancelled={cancelling} />
      <p class="min-w-0 flex-1 basis-60 text-sm text-muted-foreground">
        {#if cancelling}Nothing more is sent. A tracker that was just sent the release gets a few seconds to answer.
        {:else}{stopping
            ? 'It finishes the step it is at.'
            : 'Stop finishes the tracker it is at, and leaves the rest.'}
          Cancel ends everything at once, but cannot take back what a tracker was sent already.{/if}
      </p>
    </div>
    {#if stopError}<p class="text-destructive wrap-anywhere" role="alert">{stopError}</p>{/if}
  {/if}
  {#if outcome?.error}<p class="wrap-anywhere whitespace-pre-wrap text-destructive" role="alert">
      {outcome.error}
    </p>{/if}

  {#if outcome?.state === 'complete' && outcome.job}<MadeFiles {profile} id={outcome.job} />{/if}

  <RunLog {events} />

  {#if ended}
    <div class="flex flex-wrap gap-2">
      <NextRelease {profile} id={release} bind:found={next} button />
      <Button variant={next ? 'outline' : 'default'} onclick={() => router.go('upload')}>Upload another release</Button>
      <Button variant="outline" onclick={() => router.go('releases')}>All releases</Button>
    </div>
  {/if}
</section>
