<script lang="ts">
  // Every release worked on so far (`jobs list`, `jobs show`, `jobs answer`, `jobs resume`): the run going on, then the
  // saved jobs, newest first. A draft opens on its own page (ReleasePage). The question another is waiting on, answered
  // here, carries it on as a run on the Upload page.
  import ArrowLeftIcon from '@lucide/svelte/icons/arrow-left'
  import * as Card from '$lib/components/ui/card'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, ApiError, type DraftRow, type DraftView, type JobDetail, type JobListing } from '$lib/api'
  import { router } from '$lib/router.svelte'
  import { runs } from '$lib/runs.svelte'
  import ApprovedBar from '../components/ApprovedBar.svelte'
  import Loader from '../components/Loader.svelte'
  import QuestionForm from '../components/QuestionForm.svelte'
  import StateBadge from '../components/StateBadge.svelte'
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

  const matches = (job: JobListing) =>
    !find.trim() || `${title(job)} ${job.name}`.toLowerCase().includes(find.trim().toLowerCase())

  async function list(profile: string) {
    const [jobs, drafts] = await Promise.all([api.jobs(profile), api.drafts(profile)])
    return { jobs, drafts }
  }

  /** What a draft is waiting for, once more is known than that it is one. */
  function stateOf(job: JobListing, draft: DraftRow | undefined): string {
    if (draft?.state === 'uploading') return 'uploading'
    if (draft?.queued) return 'queued'
    return draft?.approved_at ? 'approved' : job.state
  }

  function title(job: JobListing): string {
    const { title, year } = job.summary
    return title ? `${title}${year ? ` (${year})` : ''}` : job.name
  }

  function when(iso: string): string {
    const date = new Date(iso)
    return isNaN(date.getTime()) ? iso : date.toLocaleString()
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
    return { job: await api.job(name, id) }
  }

  let resumeError = $state('')

  // a job the command line started can carry on; an archive or a desktop job is opened in NfoForge instead
  const resumable = (job: JobDetail) => ['waiting_for_input', 'failed'].includes(job.state)

  async function resume(job: JobDetail, answers: Record<string, unknown> = {}) {
    const run = await api.resume(name, job.id, answers)
    void runs.refresh()
    router.go('upload', run.id)
  }

  async function resumeOnly(job: JobDetail) {
    resumeError = ''
    try {
      await resume(job)
    } catch (err) {
      resumeError = err instanceof Error ? err.message : String(err)
    }
  }
</script>

{#snippet saved(job: JobDetail)}
  <Card.Root>
    <Card.Header>
      <Card.Title>{title(job)}</Card.Title>
      <Card.Description class="font-mono">{job.id}</Card.Description>
    </Card.Header>
    <Card.Content class="space-y-4">
      <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
        <dt class="text-muted-foreground">State</dt>
        <dd><StateBadge state={job.state} /></dd>
        {#if job.stage}<dt class="text-muted-foreground">Stage</dt>
          <dd>{job.stage}</dd>{/if}
        <dt class="text-muted-foreground">Saved</dt>
        <dd>{when(job.created_at)}</dd>
        {#if job.summary.input_path || job.summary.input_name}
          <dt class="text-muted-foreground">Media</dt>
          <dd class="font-mono break-all">
            {job.summary.input_path || job.summary.input_name}
            {#if !job.media_available}<span class="text-destructive"> (missing)</span>{/if}
          </dd>
        {/if}
        {#if job.summary.trackers.length}
          <dt class="text-muted-foreground">Trackers</dt>
          <dd>{job.summary.trackers.join(', ')}</dd>
        {/if}
        {#if job.uploaded_trackers.length}
          <dt class="text-muted-foreground">Uploaded to</dt>
          <dd class="text-success">{job.uploaded_trackers.join(', ')}</dd>
        {/if}
        {#if job.uncertain_trackers.length}
          <dt class="text-muted-foreground">May have uploaded</dt>
          <dd class="text-warning">{job.uncertain_trackers.join(', ')}</dd>
        {/if}
        {#if job.error}<dt class="text-muted-foreground">Error</dt>
          <dd class="text-destructive">{job.error}</dd>{/if}
      </dl>
      {#if job.pending}
        <div class="rounded-lg border-2 border-primary/50 p-4">
          <p class="mb-3 text-sm text-muted-foreground">
            {job.pending.waiting ? 'Waiting on this question.' : 'It stopped at this question.'} Answering it carries the
            job on from there.
          </p>
          {#key job.pending.id}
            <QuestionForm question={job.pending} onanswer={(value) => resume(job, { [job.pending!.id]: value })} />
          {/key}
        </div>
      {:else if resumable(job)}
        <div class="flex items-center gap-3">
          <Button variant="outline" onclick={() => resumeOnly(job)}>Resume</Button>
          <span class="text-sm text-muted-foreground">Carry it on from the {job.stage ?? 'first'} stage.</span>
        </div>
      {/if}
      {#if resumeError}<p class="text-destructive" role="alert">{resumeError}</p>{/if}
    </Card.Content>
  </Card.Root>
{/snippet}

{#if router.jobId}
  <a
    href={router.href('releases')}
    class="mb-4 inline-flex items-center gap-1 text-muted-foreground hover:text-foreground"
  >
    <ArrowLeftIcon class="size-4" /> All releases
  </a>
  {const id = $derived(router.jobId)}
  <Loader load={() => open(id)}>
    {#snippet children(opened)}
      {#if opened.draft}
        {#key opened.draft.id}<ReleasePage {name} draft={opened.draft} />{/key}
      {:else}{@render saved(opened.job)}{/if}
    {/snippet}
  </Loader>
{:else}
  {#if runs.current}
    <a
      href={router.href('upload', runs.current.id)}
      class="mb-4 flex flex-wrap items-center gap-3 rounded-lg border border-primary/50 bg-card p-4 hover:bg-accent"
    >
      <span class="min-w-0 flex-1 truncate font-medium">{runs.current.title}</span>
      <StateBadge state={runs.current.state} />
    </a>
  {/if}
  <Loader load={() => list(name)}>
    {#snippet children({ jobs, drafts }, reload)}
      <ApprovedBar profile={name} {drafts} {reload} />
      {const found = $derived(jobs.filter(matches))}
      {const shown = $derived(found.filter((job) => !filter || job.state === filter))}
      {#if jobs.length === 0}
        <div class="rounded-lg border border-dashed p-8 text-center text-muted-foreground">
          <p>Nothing yet. A release is kept here once it is uploaded, or when it stops at a question.</p>
          <Button class="mt-4" onclick={() => router.go('upload')}>Upload a release</Button>
        </div>
      {:else}
        <div class="mb-3 flex flex-wrap items-center gap-2">
          <Input
            data-find
            class="max-w-xs"
            aria-label="Find a release"
            placeholder="Find a release"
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
        </div>
        <div class="overflow-x-auto rounded-lg border bg-card">
          <table class="w-full text-left">
            <thead class="border-b text-muted-foreground">
              <tr>
                <th scope="col" class="px-3 py-2 font-medium">Release</th>
                <th scope="col" class="px-3 py-2 font-medium">State</th>
                <th scope="col" class="px-3 py-2 font-medium">Trackers</th>
                <th scope="col" class="px-3 py-2 font-medium">Saved</th>
              </tr>
            </thead>
            <tbody>
              {#each shown as job (job.id)}
                {const draft = $derived(drafts.find((row) => row.id === job.id))}
                <tr class="border-b last:border-0 hover:bg-accent/50">
                  <td class="px-3 py-2">
                    <a href={router.href('releases', job.id)} class="font-medium hover:underline">{title(job)}</a>
                    {#if !job.media_available && draft?.state !== 'uploading'}<span class="text-destructive">
                        (media missing)
                      </span>{/if}
                    {#if job.name !== title(job)}
                      <div class="text-xs break-all text-muted-foreground">{job.name}</div>
                    {/if}
                    {#if draft?.error}<div class="max-w-prose text-xs text-warning">{draft.error}</div>{/if}
                  </td>
                  <td class="px-3 py-2 whitespace-nowrap"><StateBadge state={stateOf(job, draft)} /></td>
                  <td class="px-3 py-2">
                    {[...new Set([...job.summary.uploaded_trackers, ...job.summary.trackers])].join(', ') || '–'}
                  </td>
                  <td class="px-3 py-2 whitespace-nowrap text-muted-foreground">{when(job.created_at)}</td>
                </tr>
              {:else}
                <tr><td colspan="4" class="px-3 py-6 text-center text-muted-foreground">None match.</td></tr>
              {/each}
            </tbody>
          </table>
        </div>
      {/if}
    {/snippet}
  </Loader>
{/if}
