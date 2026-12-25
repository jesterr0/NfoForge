<script lang="ts">
  // The Upload button of a draft in the list: says what is about to go out and where, and sends it once that is confirmed.
  import CloudUploadIcon from '@lucide/svelte/icons/cloud-upload'
  import { Button } from '$lib/components/ui/button'
  import { api, type DraftReviewed, type DraftView } from '$lib/api'
  import { router } from '$lib/router.svelte'
  import { runs } from '$lib/runs.svelte'
  import { isTicked, savedTicks } from '$lib/ticks'
  import Modal from './Modal.svelte'

  let { profile, id, name }: { profile: string; id: string; name: string } = $props()

  let open = $state(false)
  let draft = $state.raw<DraftView | null>(null)
  let error = $state('')
  let busy = $state(false)

  // it may still be worked out, or be read again after a restart of the server
  $effect(() => {
    if (!open) return
    let timer: ReturnType<typeof setTimeout>
    let current = true
    const look = async () => {
      try {
        const found = await api.draft(profile, id)
        if (!current) return
        draft = found
      } catch (err) {
        if (current) error = err instanceof Error ? err.message : String(err)
        return
      }
      timer = setTimeout(look, 1500)
    }
    void look()
    return () => {
      current = false
      clearTimeout(timer)
    }
  })

  const reviewed = $derived(draft?.parts.review?.details.trackers ?? [])
  const ticks = $derived(open ? savedTicks(profile, id) : {})
  const going = $derived(reviewed.filter((tracker) => isTicked(ticks, tracker, draft?.approved ?? null)))
  const uploads = (tracker: DraftReviewed) => draft?.request.tracker_uploads[tracker.name] ?? tracker.uploads !== false
  const sent = $derived(going.filter(uploads).length)
  const left = $derived(reviewed.filter((tracker) => !going.includes(tracker)))
  const renames = $derived(draft?.parts.review?.details.renames ?? [])

  function start() {
    draft = null
    error = ''
    open = true
  }

  async function upload() {
    busy = true
    error = ''
    try {
      await api.uploadDraft(
        profile,
        id,
        going.map((tracker) => tracker.name),
      )
      void runs.refresh()
      open = false
      router.go('releases', id)
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }
</script>

<Button size="sm" variant="outline" aria-label="Upload {name}" onclick={start}><CloudUploadIcon />Upload</Button>

{#if open}
  <Modal title="Upload this release?" class="w-[min(44rem,calc(100vw-2rem))]" onclose={() => (open = false)}>
    <div class="min-h-0 space-y-4 overflow-y-auto p-4">
      <p class="font-mono text-sm wrap-anywhere">{name}</p>
      {#if draft?.ready}
        {#if renames.length}
          <div>
            <p class="text-sm font-medium">Renamed to</p>
            {#each renames as rename (rename.from)}
              <p class="font-mono text-sm wrap-anywhere">{rename.to}</p>
            {/each}
          </div>
        {/if}
        <ul class="divide-y rounded-md border" aria-label="Goes to">
          {#each going as tracker (tracker.name)}
            <li class="space-y-0.5 p-3">
              <p class="font-medium">{tracker.label}</p>
              {#if tracker.title}<p class="font-mono text-sm wrap-anywhere">{tracker.title}</p>{/if}
              <p class="text-sm text-muted-foreground">
                {tracker.screenshots
                  ? `${tracker.screenshots} screenshots${tracker.image_host ? `, to ${tracker.image_host}` : ''}`
                  : 'No screenshots'}
              </p>
              {#if !uploads(tracker)}<p class="text-sm text-muted-foreground">
                  Not uploaded: only its torrent and NFO are made.
                </p>{/if}
              {#if tracker.problem}<p class="text-sm text-warning wrap-anywhere">{tracker.problem}</p>{/if}
            </li>
          {:else}
            <li class="p-3 text-warning">Every tracker is left out.</li>
          {/each}
        </ul>
        {#if left.length}
          <p class="text-sm text-muted-foreground">
            Left out: {left.map((tracker) => tracker.label).join(', ')}. Open the release to change that.
          </p>
        {/if}
      {:else if draft && ['needs_input', 'error'].includes(draft.state)}
        <p class="text-warning">It is not ready yet: something on its page needs you first.</p>
      {:else if draft?.blocked_by}
        <p class="text-muted-foreground" role="status">Waiting for {draft.blocked_by} to finish…</p>
      {:else if !error}
        <p class="text-muted-foreground" role="status">Working it out…</p>
      {/if}
      {#if error}<p class="text-destructive wrap-anywhere" role="alert">{error}</p>{/if}
      <div class="flex flex-wrap justify-end gap-2">
        <Button variant="ghost" onclick={() => (open = false)}>Cancel</Button>
        <Button variant="outline" href={router.href('releases', id)}>Open it</Button>
        <Button disabled={!draft?.ready || !going.length || busy} onclick={upload}>
          <CloudUploadIcon />{busy
            ? 'Starting…'
            : going.length && !sent
              ? `Make files for ${going.length} ${going.length === 1 ? 'tracker' : 'trackers'}`
              : `Upload to ${sent} ${sent === 1 ? 'tracker' : 'trackers'}`}
        </Button>
      </div>
    </div>
  </Modal>
{/if}
