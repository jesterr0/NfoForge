<script lang="ts">
  // `jobs list`, `jobs show`, `jobs answer` and `jobs resume`: saved jobs, newest first; the question one is waiting
  // on, answered here, carries the job on as a run on the Upload page.
  import ArrowLeftIcon from '@lucide/svelte/icons/arrow-left'
  import * as Card from '$lib/components/ui/card'
  import { Button } from '$lib/components/ui/button'
  import { api, type JobDetail, type JobListing } from '$lib/api'
  import { router } from '$lib/router.svelte'
  import Loader from '../components/Loader.svelte'
  import QuestionForm from '../components/QuestionForm.svelte'

  let { name }: { name: string } = $props()
  let waitingOnly = $state(false)

  const stateClass: Record<string, string> = {
    waiting_for_input: 'text-warning',
    failed: 'text-destructive',
    complete: 'text-success',
  }

  function title(job: JobListing): string {
    const { title, year } = job.summary
    return title ? `${title}${year ? ` (${year})` : ''}` : job.name
  }

  function when(iso: string): string {
    const date = new Date(iso)
    return isNaN(date.getTime()) ? iso : date.toLocaleString()
  }

  const label = (state: string) => state.replaceAll('_', ' ')

  let resumeError = $state('')

  // a job the command line started can carry on; an archive or a desktop job is opened in NfoForge instead
  const resumable = (job: JobDetail) => ['waiting_for_input', 'failed'].includes(job.state)

  async function resume(job: JobDetail, answers: Record<string, unknown> = {}) {
    const run = await api.resume(name, job.id, answers)
    location.hash = router.href('upload', run.id)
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

{#if router.jobId}
  <a href={router.href('jobs')} class="mb-4 inline-flex items-center gap-1 text-muted-foreground hover:text-foreground">
    <ArrowLeftIcon class="size-4" /> All jobs
  </a>
  <Loader load={() => api.job(name, router.jobId!)}>
    {#snippet children(job)}
      <Card.Root>
        <Card.Header>
          <Card.Title>{title(job)}</Card.Title>
          <Card.Description class="font-mono">{job.id}</Card.Description>
        </Card.Header>
        <Card.Content class="space-y-4">
          <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
            <dt class="text-muted-foreground">State</dt>
            <dd class={stateClass[job.state] ?? ''}>{label(job.state)}</dd>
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
                {job.pending.waiting ? 'Waiting on this question.' : 'It stopped at this question.'} Answering it carries
                the job on from there.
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
  </Loader>
{:else}
  <label class="mb-4 flex items-center gap-2">
    <input type="checkbox" bind:checked={waitingOnly} class="size-4 accent-primary" />
    <span>Only jobs waiting for an answer</span>
  </label>
  <Loader load={() => api.jobs(name, waitingOnly)}>
    {#snippet children(jobs)}
      {#if jobs.length === 0}
        <p class="text-muted-foreground">No saved jobs.</p>
      {:else}
        <div class="overflow-x-auto rounded-lg border bg-card">
          <table class="w-full text-left">
            <thead class="border-b text-muted-foreground">
              <tr>
                <th class="px-3 py-2 font-medium">Release</th>
                <th class="px-3 py-2 font-medium">State</th>
                <th class="px-3 py-2 font-medium">Trackers</th>
                <th class="px-3 py-2 font-medium">Saved</th>
              </tr>
            </thead>
            <tbody>
              {#each jobs as job (job.id)}
                <tr class="border-b last:border-0 hover:bg-accent/50">
                  <td class="px-3 py-2">
                    <a href={router.href('jobs', job.id)} class="font-medium hover:underline">{title(job)}</a>
                    {#if !job.media_available}<span class="text-destructive"> (media missing)</span>{/if}
                  </td>
                  <td class="px-3 py-2 {stateClass[job.state] ?? ''}">{label(job.state)}</td>
                  <td class="px-3 py-2">{job.summary.trackers.join(', ') || '–'}</td>
                  <td class="px-3 py-2 whitespace-nowrap text-muted-foreground">{when(job.created_at)}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      {/if}
    {/snippet}
  </Loader>
{/if}
