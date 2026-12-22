<script lang="ts">
  // `jobs list` and `jobs show`: saved jobs, newest first, and the question one is waiting on.
  // Answering and resuming come with the upload flow; for now `nfoforge jobs answer` does it.
  import ArrowLeftIcon from '@lucide/svelte/icons/arrow-left'
  import * as Card from '$lib/components/ui/card'
  import { api, type JobListing } from '$lib/api'
  import { router } from '$lib/router.svelte'
  import Loader from '../components/Loader.svelte'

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
            <div class="rounded-md border p-3">
              <p class="font-medium">
                {job.pending.waiting ? 'Waiting on' : 'Stopped at'}
                <code class="font-mono">{job.pending.id}</code>
              </p>
              <p class="mt-1">{job.pending.prompt}</p>
              {#if job.pending.options.length}
                <ul class="mt-2 space-y-0.5">
                  {#each job.pending.options as option (option.value)}
                    <li><code class="font-mono">{option.value}</code>: {option.label}</li>
                  {/each}
                </ul>
              {/if}
              {#if job.pending.hint}<p class="mt-2 text-muted-foreground">{job.pending.hint}</p>{/if}
              <p class="mt-3 text-muted-foreground">
                Answer it with <code>nfoforge jobs answer {job.id}</code>.
              </p>
            </div>
          {/if}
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
