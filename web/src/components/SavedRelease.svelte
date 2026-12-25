<script lang="ts">
  // A release that is not being worked on: one that was uploaded, or a run that stopped. An uploaded one can go to more
  // trackers from here, which opens it as a draft again.
  import CloudUploadIcon from '@lucide/svelte/icons/cloud-upload'
  import PencilIcon from '@lucide/svelte/icons/pencil'
  import Trash2Icon from '@lucide/svelte/icons/trash-2'
  import { Button } from '$lib/components/ui/button'
  import * as Card from '$lib/components/ui/card'
  import { Input } from '$lib/components/ui/input'
  import { api, type JobDetail } from '$lib/api'
  import { title, when } from '$lib/jobs'
  import { router } from '$lib/router.svelte'
  import { runs } from '$lib/runs.svelte'
  import MadeFiles from './MadeFiles.svelte'
  import Modal from './Modal.svelte'
  import QuestionForm from './QuestionForm.svelte'
  import StateBadge from './StateBadge.svelte'

  let { name, job, reload }: { name: string; job: JobDetail; reload: () => void } = $props()

  let error = $state('')
  let renaming = $state<string | null>(null)
  let deleting = $state(false)

  // a run going on is shown on its own page, so nothing carries this one on any more
  const cutOff = $derived(job.state === 'running')
  // a job the command line started can carry on
  const resumable = $derived(['waiting_for_input', 'failed'].includes(job.state) && !job.archived)

  async function act(call: () => Promise<unknown>) {
    error = ''
    try {
      await call()
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    }
  }

  async function resume(answers: Record<string, unknown> = {}) {
    const run = await api.resume(name, job.id, answers)
    void runs.refresh()
    router.go('upload', run.id)
  }

  /** Of the trackers it was being sent to when NfoForge closed, those that turned out to have it. */
  let there = $state<string[]>([])
  const reopen = () =>
    act(async () => {
      await api.reopenJob(name, job.id, there)
      reload() // the same address is the draft's page now
    })

  const extend = () =>
    act(async () => {
      await api.extendJob(name, job.id)
      reload() // the same address is the draft's page now
    })

  const settle = (tracker: string, there: boolean) =>
    act(async () => {
      await api.settleJob(name, job.id, { [tracker]: there })
      reload()
    })

  async function rename(event: SubmitEvent) {
    event.preventDefault()
    const text = renaming ?? ''
    renaming = null
    await act(async () => {
      await api.renameJob(name, job.id, text)
      reload()
    })
  }

  async function remove() {
    deleting = false
    await act(async () => {
      await api.deleteJob(name, job.id)
      router.go('releases')
    })
  }
</script>

<Card.Root>
  <Card.Header>
    <div class="flex items-start gap-2">
      <div class="min-w-0 flex-1">
        <Card.Title class="wrap-anywhere">{title(job)}</Card.Title>
        <Card.Description class="wrap-anywhere">{job.name === title(job) ? '' : job.name}</Card.Description>
      </div>

      <Button variant="ghost" size="icon" title="Rename" aria-label="Rename" onclick={() => (renaming = job.name)}>
        <PencilIcon />
      </Button>
      <Button variant="ghost" size="icon" title="Delete" aria-label="Delete" onclick={() => (deleting = true)}>
        <Trash2Icon />
      </Button>
    </div>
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
        <dt class="text-muted-foreground">{job.archived ? 'Not uploaded to' : 'Trackers'}</dt>
        <dd>{job.summary.trackers.join(', ')}</dd>
      {/if}
      {#if job.uploaded_trackers.length}
        <dt class="text-muted-foreground">Uploaded to</dt>
        <dd class="text-success">{job.summary.uploaded_trackers.join(', ')}</dd>
      {/if}
      {#if job.uncertain_trackers.length}
        <dt class="text-muted-foreground">May have uploaded</dt>
        <dd class="text-warning">{job.summary.uncertain_trackers.join(', ')}</dd>
      {/if}
      {#if job.error}<dt class="text-muted-foreground">Error</dt>
        <dd class="text-destructive">{job.error}</dd>{/if}
    </dl>
    {#if job.pending}
      <div class="rounded-lg border-2 border-primary/50 p-4">
        <p class="mb-3 text-sm text-muted-foreground">
          {job.pending.waiting ? 'Waiting on this question.' : 'It stopped at this question.'} Answering it carries the job
          on from there.
        </p>
        {#key job.pending.id}
          <QuestionForm question={job.pending} onanswer={(value) => resume({ [job.pending!.id]: value })} />
        {/key}
      </div>
    {:else if resumable}
      <div class="flex items-center gap-3">
        <Button variant="outline" onclick={() => act(() => resume())}>Resume</Button>
        <span class="text-sm text-muted-foreground">Carry it on from the {job.stage ?? 'first'} stage.</span>
      </div>
    {/if}
    {#if cutOff}
      <div class="space-y-3 rounded-lg border border-warning/60 p-4">
        <p>
          NfoForge was closed while this was going{#if job.archived}.{:else}, so it may have reached a tracker. Look
            there before you upload it again.{/if}
        </p>
        {#if job.cut_off_trackers.length}
          <fieldset class="space-y-2">
            <legend class="mb-2 font-medium">Tick the ones that have it</legend>
            {#each job.cut_off_trackers as tracker (tracker.name)}
              <label class="flex w-fit items-center gap-2">
                <input type="checkbox" class="size-4 accent-primary" value={tracker.name} bind:group={there} />
                <span>{tracker.label}</span>
              </label>
            {/each}
          </fieldset>
          <div class="flex flex-wrap items-center gap-3">
            <Button variant="outline" disabled={there.length === job.cut_off_trackers.length} onclick={reopen}>
              Open it again
            </Button>
            <span class="text-sm text-muted-foreground">
              {there.length === job.cut_off_trackers.length
                ? 'It is everywhere it was going, so there is nothing left to send.'
                : 'For the others. It is checked for dupes again, and nothing is sent before you press Upload.'}
            </span>
          </div>
        {/if}
      </div>
    {/if}
    {#each job.uncertain_trackers as tracker, at (tracker)}
      {const label = $derived(job.summary.uncertain_trackers[at] ?? tracker)}
      <div class="space-y-3 rounded-lg border border-warning/60 p-4">
        <p>
          Nobody could tell whether the upload to {label} went through. Look there first: it is not sent again until you say
          it is missing.
        </p>
        <div class="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onclick={() => settle(tracker, true)}>It is on {label}</Button>
          <Button size="sm" variant="outline" onclick={() => settle(tracker, false)}>It is not there</Button>
        </div>
      </div>
    {/each}
    {#if job.archived}
      <MadeFiles profile={name} id={job.id} onchange={reload} />
      <div class="flex flex-wrap items-center gap-3">
        <Button onclick={extend}><CloudUploadIcon />Send to more trackers</Button>
        <span class="text-sm text-muted-foreground">
          With the same torrent and screenshots{job.media_available ? '' : ', though its files are gone'}.
        </span>
      </div>
    {/if}
    {#if error}<p class="text-destructive wrap-anywhere" role="alert">{error}</p>{/if}
  </Card.Content>
</Card.Root>

{#if renaming !== null}
  <Modal title="Rename this release" onclose={() => (renaming = null)}>
    <form class="space-y-4 p-4" onsubmit={rename}>
      <div class="space-y-1.5">
        <label for="job-name" class="text-sm font-medium">Name</label>
        <Input id="job-name" required bind:value={renaming} />
        <p class="text-sm text-muted-foreground">Only what it is called in this list.</p>
      </div>
      <div class="flex justify-end gap-2">
        <Button variant="outline" onclick={() => (renaming = null)}>Cancel</Button>
        <Button type="submit">Rename</Button>
      </div>
    </form>
  </Modal>
{/if}

{#if deleting}
  <Modal title="Delete this release from NfoForge?" onclose={() => (deleting = false)}>
    <div class="space-y-4 p-4">
      <p>
        {#if job.archived}
          Its torrent and screenshots are deleted, and NfoForge forgets which trackers it went to. What is on the
          trackers and the release's own files stay.
        {:else}Its answers and screenshots are deleted. The release's own files stay.{/if}
      </p>
      <div class="flex justify-end gap-2">
        <Button variant="outline" onclick={() => (deleting = false)}>Keep it</Button>
        <Button variant="destructive" onclick={remove}>Delete</Button>
      </div>
    </div>
  </Modal>
{/if}
