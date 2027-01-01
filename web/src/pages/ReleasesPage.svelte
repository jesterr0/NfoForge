<script lang="ts">
  // Every release worked on so far (`jobs list`, `jobs show`, `jobs answer`, `jobs resume`): the run going on, then the
  // saved jobs, newest first. A draft opens on its own page (ReleasePage). The question another is waiting on, answered
  // here, carries it on as a run on the Upload page.
  import ArrowLeftIcon from '@lucide/svelte/icons/arrow-left'
  import Trash2Icon from '@lucide/svelte/icons/trash-2'
  import { SvelteSet } from 'svelte/reactivity'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, ApiError, type DraftRow, type DraftView, type JobDetail, type JobListing } from '$lib/api'
  import { title, when } from '$lib/jobs'
  import { router } from '$lib/router.svelte'
  import { runHref, runs } from '$lib/runs.svelte'
  import { Slide } from '$lib/slide.svelte'
  import ApprovedBar from '../components/ApprovedBar.svelte'
  import BulkBar from '../components/BulkBar.svelte'
  import Loader from '../components/Loader.svelte'
  import SavedRelease from '../components/SavedRelease.svelte'
  import UploadDraft from '../components/UploadDraft.svelte'
  import StateBadge from '../components/StateBadge.svelte'
  import NextRelease from '../components/release/NextRelease.svelte'
  import ReleasePage from './ReleasePage.svelte'

  let { name }: { name: string } = $props()

  const FILTERS = [
    { state: '', label: 'All' },
    { state: 'draft', label: 'Drafts' },
    { state: 'waiting_for_input', label: 'Has a question' },
    { state: 'failed', label: 'Failed' },
    { state: 'complete', label: 'Finished' },
  ]
  let filter = $state('')
  let find = $state('')
  const picked = new SvelteSet<string>()
  let bar = $state<BulkBar>()
  /** The releases shown that can be picked, for picking several with the mouse. */
  let offeredIds: string[] = []
  const slide = new Slide({
    shown: () => offeredIds,
    picked: () => [...picked],
    set: (next) => {
      const keep = new Set(next)
      for (const id of [...picked]) if (!keep.has(id)) picked.delete(id)
      for (const id of keep) picked.add(id)
    },
    scroller: () => document.querySelector('main')!,
  })
  /** Those that can be changed from here: drafts that are not on their way out. */
  const free = (rows: DraftRow[]) => rows.filter((row) => !row.queued && row.state !== 'uploading')

  const file = (job: JobListing) => job.summary.input_name || job.name
  const trackersOf = (job: JobListing) => [...new Set([...job.summary.uploaded_trackers, ...job.summary.trackers])]
  const words = $derived(find.toLowerCase().split(/\s+/).filter(Boolean))
  /** Every word is somewhere in its title, its names or its trackers. */
  function matches(job: JobListing): boolean {
    const text = [title(job), job.name, job.summary.input_name ?? '', ...trackersOf(job)].join(' ').toLowerCase()
    return words.every((word) => text.includes(word))
  }

  /** What can be deleted all at once. One that may be on a tracker is left to be looked at. */
  const CLEARED: Record<string, { state: string; label: string }> = {
    '': { state: 'complete', label: 'Delete finished' },
    complete: { state: 'complete', label: 'Delete finished' },
    failed: { state: 'failed', label: 'Delete failed' },
  }

  /** Look again now and then while the page is seen, for what the folder brings in. */
  const refresh = (reload: (quiet?: boolean) => void, every: number) => () => {
    const timer = setInterval(() => document.visibilityState === 'visible' && reload(true), every)
    return () => clearInterval(timer)
  }

  async function list(profile: string) {
    const [jobs, drafts, watching] = await Promise.all([api.jobs(profile), api.drafts(profile), api.watching(profile)])
    return { jobs, drafts, watching }
  }

  const DRAFTS = { working: 'working', needs_input: 'needs you', error: 'needs you', ready: 'ready' } as const
  /** What a draft is waiting for, once more is known than that it is one. */
  function stateOf(job: JobListing, draft: DraftRow | undefined): string {
    if (draft?.state === 'uploading') return 'uploading'
    if (draft?.queued) return 'queued'
    if (draft?.approved_at) return 'approved'
    // one not opened since the server started has no state of its own yet
    return draft?.state && draft.state !== 'closed' ? DRAFTS[draft.state] : job.state
  }

  type Opened = { draft: DraftView; job?: undefined } | { job: JobDetail; draft?: undefined }

  /** A draft, or one still being uploaded, to work on; anything else as it was saved. */
  async function open(id: string): Promise<Opened> {
    try {
      const draft = await api.draft(name, id)
      if (draft.state !== 'closed') return { draft }
    } catch (err) {
      if (!(err instanceof ApiError && [404, 409].includes(err.status))) throw err
    }
    try {
      return { job: await api.job(name, id) }
    } catch (err) {
      // an old address, or one of another profile; not when another was opened meanwhile
      if (err instanceof ApiError && err.status === 404 && router.jobId === id)
        router.gone('releases', 'That release is not there any more. It was deleted, or is in another profile.')
      throw err
    }
  }
</script>

<svelte:window onpointermove={slide.move} onpointerup={slide.end} onblur={slide.end} onkeydown={slide.key} />

{#if router.jobId}
  {const id = $derived(router.jobId)}
  <div class="mb-4 flex flex-wrap justify-between gap-x-4 gap-y-1">
    <a
      href={router.href('releases')}
      class="inline-flex items-center gap-1 text-muted-foreground hover:text-foreground"
    >
      <ArrowLeftIcon class="size-4" /> All releases
    </a>
    <NextRelease profile={name} {id} again={runs.current?.id} />
  </div>
  <Loader load={() => open(id)}>
    {#snippet children(opened, reload)}
      {#if opened.draft}
        {#key opened.draft.id}<ReleasePage {name} draft={opened.draft} {reload} />{/key}
      {:else}<SavedRelease {name} job={opened.job} {reload} />{/if}
    {/snippet}
  </Loader>
{:else}
  {#if runs.current}
    <a
      href={runHref(runs.current)}
      class="mb-4 flex flex-wrap items-center gap-3 rounded-lg border border-primary/50 bg-card p-4 hover:bg-accent"
    >
      <span class="min-w-0 flex-1 truncate font-medium">{runs.current.title}</span>
      <StateBadge state={runs.current.state} />
    </a>
  {/if}
  <Loader load={() => list(name)}>
    {#snippet children({ jobs, drafts, watching }, reload)}
      <ApprovedBar profile={name} {drafts} {reload} />
      <!-- one being worked out is ready, or asks something, a moment later -->
      {#if drafts.some((draft) => draft.state === 'working')}<div {@attach refresh(reload, 3000)}></div>{/if}
      {#if watching}
        <p
          {@attach refresh(reload, 10_000)}
          class={['mb-4 text-sm wrap-anywhere', watching.problem ? 'text-warning' : 'text-muted-foreground']}
        >
          {#if watching.problem}New releases are not picked up: {watching.problem}.
          {:else if watching.waiting.length}Waiting until these are copied in full: {watching.waiting.join(', ')}.
          {:else}New releases in {watching.folder} show up here by themselves.{/if}
        </p>
      {/if}
      {const found = $derived(jobs.filter(matches))}
      {const shown = $derived(found.filter((job) => !filter || job.state === filter))}
      {const draftIds = $derived(new Set(drafts.map((row) => row.id)))}
      {const sendable = $derived(new Set(free(drafts).map((row) => row.id)))}
      <!-- a draft on its way out is left alone; the server refuses any other that is being worked on -->
      {const pickable = $derived(
        new Set(
          jobs
            .filter((job) => (draftIds.has(job.id) ? sendable.has(job.id) : job.state !== 'draft'))
            .map((job) => job.id),
        ),
      )}
      {const clearable = $derived(
        shown.filter(
          (job) =>
            job.state === CLEARED[filter]?.state && pickable.has(job.id) && !job.summary.uncertain_trackers.length,
        ),
      )}
      {#if jobs.length === 0}
        <div class="rounded-lg border border-dashed p-8 text-center text-muted-foreground">
          <p>Nothing yet. A release is kept here once it is uploaded, or when it stops at a question.</p>
          <Button class="mt-4" onclick={() => router.go('upload')}>Upload a release</Button>
        </div>
      {:else}
        <div class="mb-3 flex flex-wrap items-center gap-2">
          <Input
            data-find
            type="search"
            class="max-w-xs"
            aria-label="Find a release"
            placeholder="Find by name or tracker"
            bind:value={find}
          />
          <div class="flex flex-wrap gap-1" role="group" aria-label="Show">
            {#each FILTERS as f (f.state)}
              {const count = $derived(f.state ? found.filter((job) => job.state === f.state).length : found.length)}
              <Button
                size="sm"
                variant={filter === f.state ? 'secondary' : 'ghost'}
                aria-pressed={filter === f.state}
                onclick={() => (filter = f.state)}
              >
                {f.label} <span class="text-muted-foreground tabular-nums">{count}</span>
              </Button>
            {/each}
          </div>
          {#if clearable.length}
            <Button
              size="sm"
              variant="outline"
              class="sm:ml-auto"
              disabled={bar?.working()}
              onclick={() => bar?.askDelete(clearable)}
            >
              <Trash2Icon />{CLEARED[filter].label}
              <span class="text-muted-foreground tabular-nums">{clearable.length}</span>
            </Button>
          {/if}
        </div>
        {const offered = $derived(shown.filter((job) => pickable.has(job.id)))}
        {const all = $derived(offered.length > 0 && offered.every((job) => picked.has(job.id)))}
        <!-- it can scroll, so the keyboard has to reach it -->
        <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
        <div
          class={['overflow-x-auto rounded-lg border bg-card', slide.active && 'select-none']}
          role="region"
          aria-label="Saved releases"
          tabindex="0"
          {@attach () => {
            offeredIds = offered.map((job) => job.id)
          }}
        >
          <table class="w-full text-left">
            <thead class="border-b text-muted-foreground">
              <tr>
                {#if pickable.size}
                  <td class="w-0 py-2 pl-3">
                    <input
                      type="checkbox"
                      class="block size-4 accent-primary"
                      aria-label="Pick every release shown"
                      disabled={!offered.length}
                      checked={all}
                      indeterminate={!all && offered.some((job) => picked.has(job.id))}
                      onchange={() => {
                        for (const { id } of offered) all ? picked.delete(id) : picked.add(id)
                      }}
                    />
                  </td>
                {/if}
                <th scope="col" class="px-3 py-2 font-medium">Release</th>
                <th scope="col" class="px-3 py-2 font-medium">State</th>
                <th scope="col" class="px-3 py-2 font-medium">Trackers</th>
                <th scope="col" class="px-3 py-2 font-medium">Saved</th>
                {#if sendable.size}<td></td>{/if}
              </tr>
            </thead>
            <tbody>
              {#each shown as job (job.id)}
                {const draft = $derived(drafts.find((row) => row.id === job.id))}
                <tr
                  class={['border-b last:border-0 hover:bg-accent/50', picked.has(job.id) && 'bg-accent/50']}
                  data-slide={job.id}
                  onpointerenter={() => slide.over(job.id)}
                >
                  {#if pickable.size}
                    <td>
                      {#if pickable.has(job.id)}
                        <!-- the box is the keyboard's; what is around it only makes it a bigger target -->
                        <label class="block cursor-pointer py-3 pl-3" onpointerdown={(e) => slide.press(job.id, e)}>
                          <input
                            type="checkbox"
                            class="block size-4 accent-primary"
                            aria-label="Pick {file(job)}"
                            checked={picked.has(job.id)}
                            onclick={(e) => slide.clicked(job.id) && e.preventDefault()}
                            onchange={() => slide.toggle(job.id)}
                          />
                        </label>
                      {/if}
                    </td>
                  {/if}
                  <td class="min-w-48 px-3 py-2">
                    <a href={router.href('releases', job.id)} class="font-medium hover:underline">{title(job)}</a>
                    {#if !job.media_available && draft?.state !== 'uploading'}<span class="text-destructive">
                        (media missing)
                      </span>{/if}
                    <!-- two versions of a movie have the same title -->
                    {#if file(job) !== title(job)}
                      <div class="text-xs break-all text-muted-foreground">{file(job)}</div>
                    {/if}
                    {#if draft?.error}<div class="max-w-prose text-xs text-warning">{draft.error}</div>{/if}
                  </td>
                  <td class="px-3 py-2 whitespace-nowrap"><StateBadge state={stateOf(job, draft)} /></td>
                  <td class="px-3 py-2">
                    {trackersOf(job).join(', ') || '–'}
                  </td>
                  <td class="px-3 py-2 whitespace-nowrap text-muted-foreground">{when(job.created_at)}</td>
                  {#if sendable.size}
                    <td class="w-0 py-2 pr-3">
                      {#if sendable.has(job.id)}<UploadDraft profile={name} id={job.id} name={file(job)} />{/if}
                    </td>
                  {/if}
                </tr>
              {:else}
                <tr>
                  <td colspan="6" class="px-3 py-6 text-center text-muted-foreground">
                    <p>None match.</p>
                    <Button
                      class="mt-3"
                      size="sm"
                      variant="outline"
                      onclick={() => {
                        find = ''
                        filter = ''
                      }}
                    >
                      Show all
                    </Button>
                  </td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
        {const chosen = $derived(jobs.filter((job) => picked.has(job.id) && pickable.has(job.id)))}
        <BulkBar
          bind:this={bar}
          profile={name}
          picked={chosen}
          hidden={chosen.filter((job) => !shown.includes(job)).length}
          {draftIds}
          ondone={(ids) => ids.forEach((id) => picked.delete(id))}
          onclear={() => picked.clear()}
          {reload}
        />
      {/if}
    {/snippet}
  </Loader>
{/if}
