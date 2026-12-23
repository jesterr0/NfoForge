<script lang="ts">
  // One release, from its files to its upload, on one page: whether it is the right thing, whether it looks right, and
  // where it goes. Above that is what goes on and what is asked. Anything can be changed at any time; only what depends
  // on it is worked out again. Nothing is sent and no file is renamed before Upload is pressed.
  import AudioLinesIcon from '@lucide/svelte/icons/audio-lines'
  import CheckIcon from '@lucide/svelte/icons/check'
  import LayersIcon from '@lucide/svelte/icons/layers'
  import CloudUploadIcon from '@lucide/svelte/icons/cloud-upload'
  import Trash2Icon from '@lucide/svelte/icons/trash-2'
  import XIcon from '@lucide/svelte/icons/x'
  import { onDestroy, untrack } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { api, type DraftView, type PresetValues } from '$lib/api'
  import { jump } from '$lib/jump'
  import { Release } from '$lib/release.svelte'
  import { router } from '$lib/router.svelte'
  import { runs } from '$lib/runs.svelte'
  import Modal from '../components/Modal.svelte'
  import PresetEditor from '../components/PresetEditor.svelte'
  import AudioCheck from '../components/release/AudioCheck.svelte'
  import NowBox from '../components/release/NowBox.svelte'
  import PresentationSection from '../components/release/PresentationSection.svelte'
  import ReleaseSection from '../components/release/ReleaseSection.svelte'
  import TrackersSection from '../components/release/TrackersSection.svelte'
  import UploadProgress from '../components/release/UploadProgress.svelte'

  let { name, draft }: { name: string; draft: DraftView } = $props()

  const release = untrack(() => new Release(name, draft))
  onDestroy(() => {
    release.close()
    runs.watched = null
  })

  const view = $derived(release.view)
  // also once it has failed: this page says so
  $effect(() => {
    runs.watched = view.run
  })
  const uploading = $derived(view.state === 'uploading' || view.state === 'closed')
  const going = $derived(release.going)

  // a file's or folder's own name says more than the title it was matched to
  const heading = $derived(view.request.path.split(/[\\/]/).filter(Boolean).at(-1) ?? view.name)

  const many = (n: number, one: string, more = `${one}s`) => `${n} ${n === 1 ? one : more}`
  /** What pressing Upload does, in the order it is done. */
  const plan = $derived.by(() => {
    const steps: string[] = []
    const renames = release.parts.review.details.renames?.length ?? 0
    if (renames) steps.push(`renames ${many(renames, 'item')}`)
    const hosts = [...new Set(going.map((tracker) => tracker.image_host).filter(Boolean))]
    if (hosts.length) {
      const count = Math.max(...going.map((tracker) => tracker.screenshots))
      steps.push(`sends ${many(count, 'screenshot')} to ${hosts.join(' and ')}`)
    }
    steps.push(`uploads to ${going.map((tracker) => tracker.label).join(', ')}`)
    const clients = release.options?.clients ?? []
    if (clients.length && !view.request.no_inject) steps.push(`adds the torrent to ${clients.join(', ')}`)
    return steps
  })

  const status = $derived.by(() => {
    if (view.blocked_by) return `Waiting for ${view.blocked_by} to finish`
    if (release.saving) return 'Saving'
    if (view.state === 'working') return 'Working it out'
    if (release.needsYou.length) {
      const questions = release.needsYou.every((part) => release.parts[part].question)
      return questions
        ? `${many(release.needsYou.length, 'question needs', 'questions need')} you`
        : `${many(release.needsYou.length, 'thing needs', 'things need')} you`
    }
    if (view.queued) return 'Waiting for its turn to upload'
    if (view.approved) return 'Approved'
    if (view.ready && !going.length) return 'Every tracker is left out'
    return view.ready ? 'Ready to upload' : ''
  })
  // told once it settles, not at every step on the way
  const settled = $derived(['Saving', 'Working it out'].includes(status) ? '' : status)

  const labels = (keys: string[]) =>
    keys.map((key) => release.trackers.find((tracker) => tracker.key === key)?.name ?? key).join(', ')

  /** What was set here that also fits other releases. */
  const presetFrom = (): PresetValues => {
    const { request } = view
    const hosts = [...new Set(Object.values(request.tracker_hosts))]
    return {
      trackers: release.asked.map((tracker) => tracker.code),
      image_host: hosts.length === 1 ? hosts[0] : (request.image_host ?? undefined),
      screenshot_count: request.screenshot_count ?? undefined,
      no_screenshots: request.no_screenshots || undefined,
      rename: request.rename ?? undefined,
      skip_dupe_check: request.skip_dupe_check || undefined,
      no_inject: request.no_inject || undefined,
    }
  }
  let preset = $state<PresetValues | null>(null)
  let kept = $state('')

  // there is something to look at from its names on
  const presentable = $derived(
    Boolean(view.archive) ||
      release.parts.names.details.enabled !== undefined ||
      release.parts.screenshots.details.enabled !== undefined ||
      release.needsYou.some((part) => ['names', 'screenshots'].includes(part)),
  )
  // while some of it is made again: `NowBox` says so before it was made once
  const again = $derived(release.made && view.state === 'working')
  const share = $derived.by(() => {
    const now = view.progress
    return now?.current != null && now.total ? (100 * now.current) / now.total : (now?.percent ?? null)
  })

  let listening = $state(false)
  let deleting = $state(false)
  async function remove() {
    try {
      await api.deleteDraft(name, release.id)
      release.forgetTicks()
      release.typing = {}
      router.go('releases')
    } catch (err) {
      deleting = false
      release.error = err instanceof Error ? err.message : String(err)
    }
  }
</script>

<!-- what is still being typed is sent when its field is left, also when that is by closing the page -->
<svelte:window onpagehide={() => document.activeElement instanceof HTMLElement && document.activeElement.blur()} />

<!-- the margin keeps what is jumped to out from under the pinned bar -->
<div class="space-y-3 sm:**:scroll-mt-32">
  {#if uploading}
    <h2 class="text-lg font-semibold wrap-anywhere">{view.name}</h2>
    {#if view.run}<UploadProgress id={view.run} />{:else}<p role="status">Starting the upload…</p>{/if}
  {:else}
    <p class="sr-only" role="status">{settled}</p>
    <div class="relative top-0 z-20 space-y-2 rounded-lg border bg-card p-4 shadow-sm sm:sticky">
      <div class="flex flex-wrap items-center gap-x-4 gap-y-2">
        <h2 class="min-w-0 flex-1 basis-60 text-base font-semibold wrap-anywhere">{heading}</h2>
        <div class="flex flex-wrap items-center gap-2">
          <Button
            variant="ghost"
            size="icon"
            title="Check the audio"
            aria-label="Check the audio"
            disabled={release.parts.input.state !== 'ready'}
            onclick={() => (listening = true)}
          >
            <AudioLinesIcon />
          </Button>
          {#if !view.archive}
            <Button
              variant="ghost"
              size="icon"
              title="Save as a preset"
              aria-label="Save as a preset"
              onclick={() => (preset = presetFrom())}
            >
              <LayersIcon />
            </Button>
          {/if}
          <Button
            variant="ghost"
            size="icon"
            title={view.archive ? 'Send it nowhere else' : 'Delete this draft'}
            aria-label={view.archive ? 'Send it nowhere else' : 'Delete this draft'}
            onclick={() => (view.archive ? void remove() : (deleting = true))}
          >
            {#if view.archive}<XIcon />{:else}<Trash2Icon />{/if}
          </Button>
          {#if view.approved}
            <Button size="lg" variant="outline" onclick={() => void release.takeBack()}>Take back</Button>
          {:else}
            <Button
              size="lg"
              variant="outline"
              disabled={!release.ready}
              title="Upload it later, together with the other approved ones"
              onclick={() => void release.approve()}
            >
              <CheckIcon />Approve
            </Button>
          {/if}
          <Button
            size="lg"
            disabled={!release.ready}
            aria-describedby="upload-plan"
            onclick={() => void release.upload()}
          >
            <CloudUploadIcon />{going.length ? `Upload to ${many(going.length, 'tracker')}` : 'Upload'}
          </Button>
        </div>
      </div>
      <p
        id="upload-plan"
        class={['text-sm text-muted-foreground', view.state === 'working' ? 'truncate' : 'wrap-anywhere']}
      >
        {#if release.needsYou.length && view.state !== 'working' && !release.saving && !view.blocked_by}
          <button type="button" class="font-medium text-warning hover:underline" onclick={() => jump('now')}>
            {status}.
          </button>
        {:else}
          <span class={['font-medium', release.ready && 'text-success']}>{status}.</span>
        {/if}
        {#if view.approved}
          It goes out when you press <a class="text-primary hover:underline" href={router.href('releases')}>
            Upload approved
          </a> on Releases, or now with Upload. A change here takes the approval back.
        {:else if release.ready}Upload {plan.join(', then ')}.{:else if again && view.progress}
          {view.progress.message}{view.progress.total ? ` (${view.progress.current} of ${view.progress.total})` : ''}
        {:else}Nothing has been sent.{/if}
      </p>
      <dl class="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-0.5 text-sm" aria-label="What goes out">
        {#if release.parts.names.state === 'ready' && release.outputNames.length}
          <dt class="text-muted-foreground">Output name</dt>
          <dd class="font-mono wrap-anywhere">
            {release.outputNames[0]}{release.outputNames.length > 1
              ? ` and ${release.outputNames.length - 1} more`
              : ''}
          </dd>
        {/if}
        <dt class="text-muted-foreground">Trackers</dt>
        <dd class="wrap-anywhere">
          {(view.ready ? going.map((tracker) => tracker.label) : release.asked.map((tracker) => tracker.name)).join(
            ', ',
          ) || 'none'}
        </dd>
      </dl>
      {#if release.homeless.length}
        <p class="text-sm text-warning">
          No screenshots go to {release.homeless.map((tracker) => tracker.label).join(', ')}: pick an image host under
          Trackers.
        </p>
      {/if}
      {#if kept}<p class="text-sm text-success" role="status">Saved as the preset {kept}.</p>{/if}
      {#if release.lost}<p class="text-sm text-warning">Reconnecting to the server…</p>{/if}
      {#if release.error}<p class="wrap-anywhere text-destructive" role="alert">{release.error}</p>{/if}
      {#if again}
        <!-- over the edge, so nothing moves; the words are above -->
        <div class="appear-late absolute inset-x-2 bottom-0 h-0.5 overflow-hidden rounded-full" aria-hidden="true">
          {#if share === null}<div class="progress-unknown h-full bg-primary"></div>
          {:else}<div class="h-full bg-primary transition-[width]" style:width="{share}%"></div>{/if}
        </div>
      {/if}
    </div>

    <NowBox {release} />

    {#if view.by_itself}
      <div class="flex flex-wrap items-center gap-3 rounded-lg border border-info/50 bg-card p-4">
        <p class="min-w-0 flex-1 basis-60">
          The review is turned off, so this uploads by itself once it is ready. It waits for you if it may be a dupe, or
          if you change something here.
        </p>
        <Button variant="outline" onclick={() => void release.takeBack()}>Let me look first</Button>
      </div>
    {/if}

    {#if view.error}
      <div class="space-y-2 rounded-lg border border-destructive/40 bg-destructive/5 p-4">
        <p class="font-medium text-destructive">
          {view.run ? 'The upload stopped before anything reached a tracker.' : 'Look at this release again.'}
        </p>
        <p class="wrap-anywhere whitespace-pre-wrap">{view.error}</p>
        <div class="flex flex-wrap items-center gap-2">
          {#if view.renamed.length}
            <Button size="sm" variant="outline" disabled={release.saving > 0} onclick={() => void release.undoRename()}>
              Give the files their old names back
            </Button>
          {/if}
          {#if view.run}
            <a class="text-sm text-primary hover:underline" href={router.href('upload', view.run)}>See its log</a>
          {/if}
        </div>
      </div>
    {/if}

    {#if view.archive}
      <p class="rounded-lg border bg-card p-4">
        {#if view.archive.uploaded.length}It is on {labels(view.archive.uploaded)} already.{/if}
        {#if view.archive.uncertain.length}
          It may be on {labels(view.archive.uncertain)}, which is settled on its page once you leave this one.
        {/if}
        Its files, names and screenshots stay as they were uploaded.
      </p>
    {:else}
      <ReleaseSection {release} />
    {/if}
    {#if presentable}<PresentationSection {release} />{/if}
    <TrackersSection {release} />
  {/if}
</div>

{#if preset}
  <PresetEditor
    profile={name}
    start={preset}
    note="What fits this release alone, such as its notes and its names, is left out."
    onclose={() => (preset = null)}
    onsaved={(saved) => {
      preset = null
      kept = saved
    }}
  />
{/if}

{#if listening}<AudioCheck profile={name} id={release.id} onclose={() => (listening = false)} />{/if}

{#if deleting}
  <Modal title="Delete this draft?" onclose={() => (deleting = false)}>
    <div class="space-y-4 p-4">
      <p>What was worked out and changed here is deleted, with its screenshots. The release's own files stay.</p>
      <div class="flex justify-end gap-2">
        <Button variant="outline" onclick={() => (deleting = false)}>Keep it</Button>
        <Button variant="destructive" onclick={remove}>Delete the draft</Button>
      </div>
    </div>
  </Modal>
{/if}
