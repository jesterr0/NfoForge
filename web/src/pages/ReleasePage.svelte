<script lang="ts">
  // One release, from its files to its upload, on one page: whether it is the right thing, whether it looks right, and
  // where it goes. Above that is what goes on and what is asked. Anything can be changed at any time; only what depends
  // on it is worked out again. Nothing is sent and no file is renamed before Upload is pressed.
  import AudioLinesIcon from '@lucide/svelte/icons/audio-lines'
  import CheckIcon from '@lucide/svelte/icons/check'
  import CircleAlertIcon from '@lucide/svelte/icons/circle-alert'
  import EllipsisIcon from '@lucide/svelte/icons/ellipsis'
  import LayersIcon from '@lucide/svelte/icons/layers'
  import CloudUploadIcon from '@lucide/svelte/icons/cloud-upload'
  import Trash2Icon from '@lucide/svelte/icons/trash-2'
  import XIcon from '@lucide/svelte/icons/x'
  import { onDestroy, tick, untrack } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import * as DropdownMenu from '$lib/components/ui/dropdown-menu'
  import { api, type DraftView, type PresetValues } from '$lib/api'
  import { jump } from '$lib/jump'
  import { Release } from '$lib/release.svelte'
  import { router } from '$lib/router.svelte'
  import { runs } from '$lib/runs.svelte'
  import Modal from '../components/Modal.svelte'
  import PresetEditor from '../components/PresetEditor.svelte'
  import AudioCheck from '../components/release/AudioCheck.svelte'
  import FinalCheck from '../components/release/FinalCheck.svelte'
  import NowBox from '../components/release/NowBox.svelte'
  import PresentationSection from '../components/release/PresentationSection.svelte'
  import ReleaseSection from '../components/release/ReleaseSection.svelte'
  import TrackersSection from '../components/release/TrackersSection.svelte'
  import UploadProgress from '../components/release/UploadProgress.svelte'

  let { name, draft, reload }: { name: string; draft: DraftView; reload: () => void } = $props()

  /** Being deleted from here, which needs no word about it being gone. */
  let leaving = false
  const release = untrack(() => new Release(name, draft, () => !leaving && reload()))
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
  const sentTo = $derived(going.filter((tracker) => release.uploads(tracker.name)))
  /** Those whose files are only made, to upload by hand. */
  const madeFor = $derived(going.filter((tracker) => !release.uploads(tracker.name)))
  /** Another release's upload, which this one's waits for. */
  const other = $derived(runs.current && runs.current.draft !== release.id ? runs.current.title : '')

  // a file's or folder's own name says more than the title it was matched to
  const heading = $derived(view.request.path.split(/[\\/]/).filter(Boolean).at(-1) ?? view.name)

  const many = (n: number, one: string, more = `${one}s`) => `${n} ${n === 1 ? one : more}`
  const list = (items: string[]) =>
    items.length < 2 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items.at(-1)}`
  /** What pressing Upload does, in the order it is done. */
  const plan = $derived.by(() => {
    const steps: string[] = []
    const renames = release.parts.review.details.renames?.length ?? 0
    if (renames) steps.push(`renames ${many(renames, 'item')}`)
    const hosts = [...new Set(going.map((tracker) => tracker.image_host).filter(Boolean))]
    if (hosts.length) {
      const count = Math.max(...going.map((tracker) => tracker.screenshots))
      steps.push(`sends ${many(count, 'screenshot')} to ${list(hosts)}`)
    }
    if (madeFor.length)
      steps.push(`makes the torrent and NFO for ${list(madeFor.map((tracker) => tracker.label))} without uploading`)
    if (sentTo.length) steps.push(`sends the release to ${list(sentTo.map((tracker) => tracker.label))}`)
    const clients = release.options?.clients ?? []
    if (sentTo.length && clients.length && !view.request.no_inject) steps.push(`adds the torrent to ${list(clients)}`)
    return list(steps)
  })

  const status = $derived.by(() => {
    if (view.queued) return 'Waiting for its turn to upload'
    if (view.blocked_by && !view.ready) return `Waiting for ${view.blocked_by} to finish`
    if (release.saving) return 'Saving'
    if (view.state === 'working') return 'Working it out'
    if (release.needsYou.length) {
      const questions = release.needsYou.every((part) => release.parts[part].question)
      return questions
        ? `${many(release.needsYou.length, 'question needs', 'questions need')} you`
        : `${many(release.needsYou.length, 'thing needs', 'things need')} you`
    }
    if (view.approved) return 'Approved'
    if (view.ready && !going.length) return 'Every tracker is left out'
    return view.ready ? (sentTo.length ? 'Ready to upload' : 'Ready') : ''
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

  /** The way down the page, with what there is to look at in each section. */
  const sections = $derived(
    [
      // its episodes are what there is to check in it
      {
        at: release.toCheck.release > release.oddMatch ? 'episodes' : 'release',
        title: 'Release',
        check: release.toCheck.release,
      },
      { at: 'presentation', title: 'Presentation', check: release.toCheck.presentation },
      { at: 'trackers', title: 'Trackers', check: release.toCheck.trackers },
    ].filter(({ title }) => (title !== 'Release' || !view.archive) && (title !== 'Presentation' || presentable)),
  )
  /** What stopped the upload also stops a part of the release: it is said there, once. */
  const repeated = $derived(
    Boolean(view.error) && release.needsYou.some((part) => release.parts[part].problem === view.error),
  )
  // the file's name again says nothing new
  const output = $derived(
    release.parts.names.details.names?.length && release.outputNames[0] !== heading ? release.outputNames[0] : '',
  )

  // what is jumped to, or reached with the keyboard, stays out from under the pinned bar
  let bar = $state<HTMLElement>()
  let barHeight = $state(0)
  let footHeight = $state(0)
  $effect(() => {
    const main = bar?.closest('main')
    main?.style.setProperty('--pinned-top', `${barHeight + 12}px`)
    main?.style.setProperty('--pinned-bottom', `${footHeight + 12}px`)
    return () => {
      main?.style.removeProperty('--pinned-top')
      main?.style.removeProperty('--pinned-bottom')
    }
  })

  const titles = $derived(Object.fromEntries(release.reviewed.map((tracker) => [tracker.name, tracker.title])))

  // what its menu opened gives the focus back to the menu: the line in it is gone by then
  let more = $state<HTMLElement | null>(null)
  const closed = () => void tick().then(() => more?.focus())

  /** The last look is open, before it is uploaded or approved. */
  let checking = $state<'upload' | 'approve' | null>(null)
  let listening = $state(false)
  let deleting = $state(false)
  async function remove() {
    leaving = true
    try {
      await api.deleteDraft(name, release.id)
      release.forgetTicks()
      release.typing = {}
      router.go('releases')
    } catch (err) {
      leaving = false
      deleting = false
      release.error = err instanceof Error ? err.message : String(err)
    }
  }
</script>

<!-- what is still being typed is sent when its field is left, also when that is by closing the page -->
<svelte:window onpagehide={() => document.activeElement instanceof HTMLElement && document.activeElement.blur()} />

{#snippet failed()}
  {#if view.renamed.length}
    <Button size="sm" variant="outline" disabled={release.saving > 0} onclick={() => void release.undoRename()}>
      Give the files their old names back
    </Button>
  {/if}
  {#if view.run}
    <a class="text-sm text-primary hover:underline" href={router.href('upload', view.run)}>See its log</a>
  {/if}
{/snippet}

{#snippet go()}
  {#if view.approved}
    <Button
      size="lg"
      variant="outline"
      aria-keyshortcuts="A"
      data-key="approve"
      onclick={() => void release.takeBack()}
    >
      Take back
    </Button>
  {:else}
    <Button
      size="lg"
      variant="outline"
      disabled={!release.ready}
      title="Upload it later, together with the other approved ones"
      aria-keyshortcuts="A"
      data-key="approve"
      onclick={() => (checking = 'approve')}
    >
      <CheckIcon />Approve
    </Button>
  {/if}
  <Button
    size="lg"
    class="max-sm:flex-1"
    disabled={!release.ready || view.queued}
    aria-describedby="upload-plan"
    aria-keyshortcuts="Control+Enter"
    data-key="upload"
    onclick={() => (checking = 'upload')}
  >
    <CloudUploadIcon />{sentTo.length
      ? `Upload to ${many(sentTo.length, 'tracker')}`
      : madeFor.length
        ? `Make files for ${many(madeFor.length, 'tracker')}`
        : 'Upload'}
  </Button>
{/snippet}

<div class="space-y-3">
  {#if uploading}
    <h2 class="text-lg font-semibold wrap-anywhere">{view.name}</h2>
    {#if view.run}<UploadProgress id={view.run} profile={name} release={release.id} {titles} />
    {:else}<p role="status">Starting the upload…</p>{/if}
  {:else}
    <p class="sr-only" role="status">{settled}</p>
    <div
      bind:this={bar}
      bind:offsetHeight={barHeight}
      class="relative top-0 z-20 space-y-1.5 rounded-lg border bg-card px-4 py-3 sm:raised sm:sticky"
    >
      <div class="flex items-start gap-x-4 gap-y-2">
        <h2 class="min-w-0 flex-1 self-center text-base font-semibold wrap-anywhere">{heading}</h2>
        <div class="flex shrink-0 items-center gap-2">
          <DropdownMenu.Root>
            <DropdownMenu.Trigger>
              {#snippet child({ props })}
                <Button {...props} bind:ref={more} size="lg" variant="ghost">
                  <EllipsisIcon /><span class="max-sm:sr-only">More</span>
                </Button>
              {/snippet}
            </DropdownMenu.Trigger>
            <DropdownMenu.Content align="end" class="w-56">
              <DropdownMenu.Item disabled={release.parts.input.state !== 'ready'} onSelect={() => (listening = true)}>
                <AudioLinesIcon />Check the audio
              </DropdownMenu.Item>
              {#if !view.archive}
                <DropdownMenu.Item onSelect={() => (preset = presetFrom())}>
                  <LayersIcon />Save as a preset
                </DropdownMenu.Item>
              {/if}
              <DropdownMenu.Separator />
              {#if view.archive}
                <DropdownMenu.Item onSelect={() => void remove()}><XIcon />Send it nowhere else</DropdownMenu.Item>
              {:else}
                <DropdownMenu.Item variant="destructive" onSelect={() => (deleting = true)}>
                  <Trash2Icon />Delete this draft
                </DropdownMenu.Item>
              {/if}
            </DropdownMenu.Content>
          </DropdownMenu.Root>
          <!-- on a phone they are at the bottom, where the thumb is -->
          <div class="flex items-center gap-2 max-sm:hidden">{@render go()}</div>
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
        {#if view.queued}
          It goes out by itself{other ? ` once ${other} is done` : ''}, unless you take it back or change something
          here.
        {:else if view.approved}
          It goes out when you press <a class="text-primary hover:underline" href={router.href('releases')}>
            Upload approved
          </a> on Releases, or now with Upload. A change here takes the approval back.
        {:else if release.ready}{sentTo.length ? 'Upload' : 'It'}
          {plan}{other ? `, once ${other} is done` : ''}.{:else if again && view.progress}
          {view.progress.message}{view.progress.total ? ` (${view.progress.current} of ${view.progress.total})` : ''}
        {:else}Nothing has been sent.{/if}
      </p>
      <nav class="flex flex-wrap gap-x-5 gap-y-1 text-sm" aria-label="Sections of this release">
        {#each sections as { at, title, check } (title)}
          <button
            type="button"
            class="flex items-center gap-1.5 rounded-sm text-muted-foreground outline-none hover:text-foreground hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
            onclick={() => jump(at)}
          >
            {title}
            {#if check}
              <span class="flex items-center gap-1 font-medium text-warning">
                <CircleAlertIcon class="size-4" />{check} to check
              </span>
            {/if}
          </button>
        {/each}
      </nav>
      {#if release.homeless.length}
        <p class="text-sm text-warning">
          No screenshots go to
          {#each release.homeless as tracker, i (tracker.name)}
            {i ? ', ' : ''}<button
              type="button"
              class="font-medium underline"
              onclick={() => jump(`host-${tracker.name}`)}
            >
              {tracker.label}
            </button>{/each}: pick an image host for {release.homeless.length === 1 ? 'it' : 'each'}.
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

    <!-- under the bar and not in it: it scrolls away, so the bar stays small -->
    {#if output || (!release.made && release.asked.length)}
      <dl class="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-0.5 px-4 text-sm" aria-label="What goes out">
        {#if output}
          <dt class="text-muted-foreground">Output name</dt>
          <dd class="font-mono wrap-anywhere">
            {output}{release.outputNames.length > 1 ? ` and ${release.outputNames.length - 1} more` : ''}
          </dd>
        {/if}
        {#if !release.made && release.asked.length}
          <dt class="text-muted-foreground">Trackers</dt>
          <dd class="wrap-anywhere">{release.asked.map((tracker) => tracker.name).join(', ')}</dd>
        {/if}
      </dl>
    {/if}

    <NowBox
      {release}
      failed={repeated ? failed : undefined}
      ondelete={view.archive ? undefined : () => (deleting = true)}
    />

    {#if view.by_itself}
      <div class="flex flex-wrap items-center gap-3 rounded-lg border border-info/50 bg-card p-4">
        <p class="min-w-0 flex-1 basis-60">
          The review is turned off, so this uploads by itself once it is ready. It waits for you if it may be a dupe, or
          if you change something here.
        </p>
        <Button variant="outline" onclick={() => void release.takeBack()}>Let me look first</Button>
      </div>
    {/if}

    {#if view.error && !repeated}
      <div class="space-y-2 rounded-lg border border-destructive/40 bg-destructive/5 p-4">
        <p class="font-medium text-destructive">
          {view.run ? 'The upload stopped before anything reached a tracker.' : 'Look at this release again.'}
        </p>
        <p class="wrap-anywhere whitespace-pre-wrap">{view.error}</p>
        <div class="flex flex-wrap items-center gap-2">{@render failed()}</div>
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
    <div
      bind:offsetHeight={footHeight}
      class="raised sticky bottom-0 z-20 flex gap-2 rounded-lg border bg-card p-3 sm:hidden"
      role="group"
      aria-label="Send it"
    >
      {@render go()}
    </div>
  {/if}
</div>

{#if preset}
  <PresetEditor
    profile={name}
    start={preset}
    note="What fits this release alone, such as its notes and its names, is left out."
    onclose={() => {
      preset = null
      closed()
    }}
    onsaved={(saved) => {
      preset = null
      kept = saved
    }}
  />
{/if}

{#if listening}<AudioCheck
    profile={name}
    id={release.id}
    onclose={() => {
      listening = false
      closed()
    }}
  />{/if}

{#if checking && !uploading}
  <FinalCheck
    {release}
    approving={checking === 'approve'}
    onclose={() => (checking = null)}
    ondone={() => (checking = null)}
  />
{/if}

{#if deleting}
  <Modal
    title="Delete this draft?"
    onclose={() => {
      deleting = false
      closed()
    }}
  >
    <div class="space-y-4 p-4">
      <p>What was worked out and changed here is deleted, with its screenshots. The release's own files stay.</p>
      <div class="flex justify-end gap-2">
        <Button
          variant="outline"
          onclick={() => {
            deleting = false
            closed()
          }}
        >
          Keep it
        </Button>
        <Button variant="destructive" onclick={remove}>Delete the draft</Button>
      </div>
    </div>
  </Modal>
{/if}
