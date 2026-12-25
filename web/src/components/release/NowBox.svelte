<script lang="ts">
  // The one place that says what goes on: what is being worked out, what is asked, and what went wrong with what it
  // takes to put it right. Gone once the release is there to look at and nothing is asked.
  import RefreshCwIcon from '@lucide/svelte/icons/refresh-cw'
  import SearchIcon from '@lucide/svelte/icons/search'
  import { tick, type Snippet } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import type { PartName, Progress } from '$lib/api'
  import { jump } from '$lib/jump'
  import type { Release } from '$lib/release.svelte'
  import PairList from '../PairList.svelte'
  import ProgressBar from '../ProgressBar.svelte'
  import QuestionForm from '../QuestionForm.svelte'
  import EpisodeTable from './EpisodeTable.svelte'
  import TitleSearch from './TitleSearch.svelte'

  let {
    release,
    failed,
    ondelete,
  }: {
    release: Release
    /** What there is to do about an upload that failed for the reason shown here. */
    failed?: Snippet
    /** Asks whether to delete the draft; left out for a release that is out already. */
    ondelete?: () => void
  } = $props()

  const PARTS: Record<PartName, { doing: string; about: string; section: [id: string, title: string] | null }> = {
    input: { doing: 'Checking the files', about: 'the files', section: null },
    match: { doing: 'Finding the title', about: 'the title', section: null },
    episodes: { doing: 'Matching the episodes', about: 'the episodes', section: null },
    names: { doing: 'Making the names', about: 'the names', section: ['presentation', 'Presentation'] },
    trackers: { doing: 'Looking at the trackers', about: 'the trackers', section: ['trackers', 'Trackers'] },
    notes: { doing: 'Reading the notes', about: 'the notes', section: ['presentation', 'Presentation'] },
    screenshots: {
      doing: 'Making the screenshots',
      about: 'the screenshots',
      section: ['presentation', 'Presentation'],
    },
    review: { doing: 'Making the titles and NFOs', about: 'the titles and NFOs', section: ['trackers', 'Trackers'] },
  }

  const { view } = $derived(release)
  const parts = $derived(release.parts)

  // several files can be given their episodes one after the other, so their rows stay while the first is taken in
  let giving = $state(false)
  $effect(() => {
    if (release.needsYou.includes('episodes')) giving = true
    else if (parts.episodes.state === 'ready' || parts.match.state !== 'ready') giving = false
  })
  const asks = $derived(
    (Object.keys(PARTS) as PartName[]).filter(
      (part) => release.needsYou.includes(part) || (part === 'episodes' && giving && parts.match.state === 'ready'),
    ),
  )
  const unsettled = $derived((parts.episodes.details.files ?? []).filter((file) => file.problem))
  const unmatched = $derived(unsettled.filter((file) => file.problem === 'unmatched').length)

  // once it was made, the line at the top of the page says when some of it is made again
  const working = $derived(
    !release.made && release.current && (!asks.length || parts[release.current].state === 'working')
      ? release.current
      : null,
  )
  const doing = $derived.by(() => {
    if (!working) return ''
    if (view.blocked_by) return `Waiting for ${view.blocked_by} to finish`
    if (working === release.answered) return `Got it. Carrying on with ${PARTS[working].about}`
    if (working === 'trackers' && !release.request.skip_dupe_check) return 'Looking for dupes'
    return PARTS[working].doing
  })
  const progress = $derived<Progress>({
    stage: '',
    message: '',
    current: null,
    total: null,
    percent: null,
    ...view.progress,
  })

  /** Every tracker may have it already or bans its group, and the answer was not to go on. */
  const declined = $derived(parts.trackers.state === 'error' && view.answers.dupes_found === false)

  let searching = $state(false)
  let box = $state<HTMLElement>()

  // what had the focus goes away with its question; the focus stays here then
  let inside = false
  $effect(() => {
    void [asks, working]
    void tick().then(() => {
      if (inside && (!document.activeElement || document.activeElement === document.body))
        box?.focus({ preventScroll: true })
    })
  })
</script>

<!-- always there, so the focus has a place to stay -->
<div
  id="now"
  bind:this={box}
  tabindex="-1"
  role="group"
  aria-label="Now"
  onfocusin={() => (inside = true)}
  onfocusout={(e) => {
    if (e.relatedTarget instanceof Node && !box?.contains(e.relatedTarget)) inside = false
  }}
  class={[
    'rounded-lg outline-none focus-visible:ring-3 focus-visible:ring-ring/50',
    asks.length || working ? 'border bg-card' : 'mb-0!',
    asks.length > 0 && 'border-2 border-primary/60',
  ]}
>
  <div class="divide-y">
    {#each asks as part (part)}
      {const at = $derived(parts[part])}
      {const { about, section } = $derived(PARTS[part])}
      <section class="space-y-4 p-4" aria-label="About {about}">
        {#if part === 'trackers' && declined}
          <!-- what was asked for, so not shown as something that went wrong -->
          <p class="font-medium wrap-anywhere">{at.problem}</p>
          <p class="text-sm text-muted-foreground">
            Nothing more is made for it. Pick other trackers below, go on anyway, or delete it.
          </p>
          <div class="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={release.saving > 0}
              onclick={() => void release.change({ answers: { dupes_found: true } })}
            >
              Go on anyway
            </Button>
            <Button size="sm" variant="outline" disabled={release.saving > 0} onclick={() => release.redo(part)}>
              <RefreshCwIcon />Check again
            </Button>
            {#if ondelete}<Button size="sm" variant="outline" onclick={ondelete}>Delete this draft</Button>{/if}
          </div>
        {:else if at.problem}
          <div class="flex flex-wrap items-start gap-3 rounded-md border border-destructive/40 bg-destructive/5 p-3">
            <p class="min-w-0 flex-1 basis-60 wrap-anywhere whitespace-pre-wrap text-destructive">
              {#if failed && at.problem === view.error}
                <span class="block font-medium">The upload stopped before anything reached a tracker.</span>
              {/if}{at.problem}
            </p>
            {#if at.problem === view.error}{@render failed?.()}{/if}
            {#if at.state === 'error'}
              <Button size="sm" variant="outline" disabled={release.saving > 0} onclick={() => release.redo(part)}>
                <RefreshCwIcon />Try again
              </Button>
            {/if}
          </div>
        {/if}

        {#if part === 'episodes'}
          {#if unmatched}
            <p class="font-medium">
              {unmatched === 1
                ? 'One file has no episode yet. Give it a season and an episode.'
                : `${unmatched} files have no episode yet. Give each a season and an episode.`}
            </p>
          {/if}
          {#if unsettled.length}
            <EpisodeTable {release} files={unsettled} label="Files without their own episode" />
          {/if}
        {:else if at.question}
          {#key at.question.id}
            <QuestionForm
              question={at.question}
              {release}
              hints={false}
              onanswer={(value) => release.answer(at.question!.id, value)}
            />
          {/key}
        {/if}

        {#if part === 'input' && at.state === 'error' && parts.input.details.pairs?.length}
          <PairList pairs={parts.input.details.pairs} {release} />
        {:else if part === 'match'}
          {#if searching || at.state === 'error'}
            <TitleSearch {release} onclose={at.state === 'error' ? undefined : () => (searching = false)} />
          {:else}
            <Button variant="outline" size="sm" onclick={() => (searching = true)}>
              <SearchIcon />Look for another title
            </Button>
          {/if}
        {:else if section && !at.question}
          <Button variant="outline" size="sm" onclick={() => jump(section[0])}>Go to {section[1]}</Button>
        {/if}
      </section>
    {/each}

    {#if working}
      <div class="space-y-2 p-4">
        <p class="font-medium">{doing}</p>
        <ProgressBar {progress} label={doing} />
      </div>
    {/if}
  </div>
</div>
