<script lang="ts">
  // What can be done to several releases at once: any of them deleted, and the drafts among them approved or given the
  // same trackers or notes. Pinned to the bottom, so a long list neither hides it nor moves when it shows up.
  import { tick, untrack } from 'svelte'
  import { SvelteSet } from 'svelte/reactivity'
  import { Button } from '$lib/components/ui/button'
  import { api, type DraftChanges, type JobListing, type Tracker } from '$lib/api'
  import { textClass } from '$lib/form'
  import { title } from '$lib/jobs'
  import Modal from './Modal.svelte'

  let {
    profile,
    picked,
    hidden,
    draftIds,
    ondone,
    onclear,
    reload,
  }: {
    profile: string
    picked: JobListing[]
    /** How many of them the search or the state picked leaves out of the list. */
    hidden: number
    draftIds: ReadonlySet<string>
    /** These need not stay picked. */
    ondone: (ids: string[]) => void
    onclear: () => void
    reload: (quiet?: boolean) => void
  } = $props()

  let asking = $state<'change' | 'delete' | null>(null)
  let busy = $state(false)
  let done = $state('')
  /** Those it could not be done to, and why. */
  let left = $state<{ name: string; why: string }[]>([])
  let at = $state(0)
  let total = $state(0)
  let height = $state(0)
  let status = $state<HTMLElement>()

  const count = (n: number, what: string) => `${n} ${what}${n === 1 ? '' : 's'}`
  const many = (n: number) => count(n, 'release')
  const fileName = (row: JobListing) => row.summary.input_name || title(row)

  const drafts = $derived(picked.filter((row) => draftIds.has(row.id)))
  /** With others picked too, a button says how many it is for. */
  const some = $derived(drafts.length < picked.length ? ` ${count(drafts.length, 'draft')}` : '')

  // what the focus moves to is not left under the bar
  $effect(() => {
    const main = document.querySelector('main')
    if (!height) return
    main?.style.setProperty('--pinned-bottom', `${height + 28}px`)
    return () => main?.style.removeProperty('--pinned-bottom')
  })

  // picking more starts something new: what was done before is old news
  let before = 0
  $effect(() => {
    const now = picked.length
    if (now > before && !untrack(() => busy)) {
      done = ''
      left = []
    }
    before = now
  })

  let doomed = $state.raw<JobListing[]>([])
  const doomedDrafts = $derived(doomed.filter((row) => draftIds.has(row.id)).length)
  const sent = $derived(doomed.some((row) => row.archived))
  const unsure = $derived(doomed.filter((row) => row.summary.uncertain_trackers.length).length)

  export const working = () => busy

  /** Asks whether to delete these, which need not be picked. */
  export function askDelete(rows: JobListing[]) {
    doomed = [...rows]
    asking = 'delete'
  }

  async function each(what: string, rows: JobListing[], act: (row: JobListing) => Promise<unknown>) {
    busy = true
    done = ''
    left = []
    at = 0
    total = rows.length
    asking = null
    const did: string[] = []
    // one after the other: each may set its release to work again
    for (const row of rows) {
      try {
        await act(row)
        did.push(row.id)
      } catch (err) {
        left.push({ name: fileName(row), why: err instanceof Error ? err.message : String(err) })
      }
      at++
    }
    done = `${what} ${many(did.length)}.`
    busy = false
    ondone(did)
    reload(true)
    // the button that had the focus may be gone
    await tick()
    if (document.activeElement === document.body) status?.focus()
  }

  let trackers = $state<Tracker[]>([])
  let every = $state(false)
  const codes = new SvelteSet<string>()
  let sets = $state({ trackers: false, notes: false })
  let notes = $state('')
  const shown = $derived(trackers.filter((t) => every || t.credentials === 'set'))
  const nothing = $derived((!sets.trackers && !sets.notes) || (sets.trackers && !codes.size))

  async function change() {
    codes.clear()
    sets = { trackers: false, notes: false }
    notes = ''
    asking = 'change'
    trackers = await api.trackers(profile).catch(() => [])
  }

  function apply(e: SubmitEvent) {
    e.preventDefault()
    const changes: DraftChanges = {}
    if (sets.trackers) changes.trackers = [...codes]
    if (sets.notes) changes.release_notes = notes.trim() ? notes : null
    void each('Changed', drafts, (row) => api.changeDraft(profile, row.id, changes))
  }

  const approve = () =>
    each('Approved', drafts, async (row) => {
      const draft = await api.draft(profile, row.id)
      if (!draft.ready) throw new Error('It is not ready. Open it to see what it needs.')
      const problems = (draft.parts.review?.details.trackers ?? []).filter((t) => t.problem)
      if (problems.length)
        throw new Error(`Look at ${problems.map((t) => t.label).join(', ')} first: open it and approve it there.`)
      await api.approveDraft(
        profile,
        row.id,
        (draft.parts.review?.details.trackers ?? []).map((t) => t.name),
      )
    })
</script>

{#if picked.length || done || busy}
  <div
    bind:offsetHeight={height}
    class="raised sticky bottom-4 z-20 mt-3 space-y-2 rounded-lg border border-primary/50 bg-card p-3"
    role="group"
    aria-label="Picked releases"
  >
    <div class="flex flex-wrap items-center gap-2">
      <p bind:this={status} class="min-w-0 flex-1 basis-40 outline-none" role="status" tabindex="-1">
        {#if busy}Working…{:else}
          {done}
          {#if picked.length}{many(picked.length)} picked{hidden ? `, ${hidden} not shown` : ''}{/if}
        {/if}
      </p>
      {#if busy && total > 1}
        <progress class="w-32 accent-primary" aria-label="Releases done" value={at} max={total}></progress>
      {/if}
      {#if picked.length}
        {#if drafts.length}
          <Button size="sm" variant="outline" disabled={busy} onclick={change}>Change{some}…</Button>
          <Button size="sm" variant="outline" disabled={busy} onclick={approve}>Approve{some}</Button>
        {/if}
        <Button size="sm" variant="outline" disabled={busy} onclick={() => askDelete(picked)}>Delete…</Button>
      {/if}
      <Button
        size="sm"
        variant="ghost"
        disabled={busy}
        onclick={() => {
          done = ''
          left = []
          onclear()
        }}
      >
        {picked.length ? 'Pick none' : 'Close'}
      </Button>
    </div>
    {#if left.length}
      <ul class="max-h-40 space-y-1 overflow-y-auto text-sm" role="alert">
        {#each left as item, at (at)}
          <li class="wrap-anywhere"><span class="font-medium">{item.name}:</span> {item.why}</li>
        {/each}
      </ul>
    {/if}
  </div>
{/if}

{#if asking === 'change'}
  <Modal title="Change {some ? count(drafts.length, 'draft') : many(drafts.length)}" onclose={() => (asking = null)}>
    <form class="min-h-0 space-y-4 overflow-y-auto p-4" onsubmit={apply}>
      <fieldset class="space-y-2">
        <legend class="sr-only">Trackers</legend>
        <label class="flex items-center gap-2 font-medium">
          <input type="checkbox" class="size-4 accent-primary" bind:checked={sets.trackers} />Send all of them to
        </label>
        {#if sets.trackers}
          <div class="grid gap-x-4 gap-y-1.5 pl-6 sm:grid-cols-2">
            {#each shown as item (item.code)}
              <label class="flex items-center gap-2">
                <input
                  type="checkbox"
                  class="size-4 accent-primary"
                  checked={codes.has(item.code)}
                  onchange={(e) => (e.currentTarget.checked ? codes.add(item.code) : codes.delete(item.code))}
                />{item.name}
              </label>
            {/each}
          </div>
          {#if trackers.some((t) => t.credentials !== 'set')}
            <button
              type="button"
              class="ml-6 text-sm text-primary hover:underline"
              aria-expanded={every}
              onclick={() => (every = !every)}
            >
              {every ? 'Hide the ones not set up' : 'Show the ones not set up'}
            </button>
          {/if}
        {/if}
      </fieldset>
      <div class="space-y-2">
        <label class="flex items-center gap-2 font-medium">
          <input type="checkbox" class="size-4 accent-primary" bind:checked={sets.notes} />Give all of them these
          release notes
        </label>
        {#if sets.notes}
          <textarea class={[textClass, 'min-h-24']} aria-label="Release notes" rows="4" bind:value={notes}></textarea>
          <p class="text-xs text-muted-foreground">Left empty, they go back to what each had by itself.</p>
        {/if}
      </div>
      <p class="text-sm text-muted-foreground">The rest of each release stays as it is.</p>
      <div class="flex justify-end gap-2">
        <Button variant="ghost" onclick={() => (asking = null)}>Cancel</Button>
        <Button type="submit" disabled={busy || nothing}>
          Change {some ? count(drafts.length, 'draft') : many(drafts.length)}
        </Button>
      </div>
    </form>
  </Modal>
{:else if asking === 'delete'}
  <Modal title="Delete {many(doomed.length)} from NfoForge?" onclose={() => (asking = null)}>
    <div class="min-h-0 space-y-4 overflow-y-auto p-4">
      <!-- it can scroll, so the keyboard has to reach it -->
      <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
      <div
        class="max-h-48 overflow-y-auto rounded-md border px-3 py-2 text-sm"
        role="region"
        aria-label="What is deleted"
        tabindex="0"
      >
        <ul class="space-y-1">
          {#each doomed as row (row.id)}<li class="wrap-anywhere">{fileName(row)}</li>{/each}
        </ul>
      </div>
      {#if unsure}
        <p class="text-warning">
          Nobody could tell whether an upload of {many(unsure)} went through. Look on the tracker first: once deleted, NfoForge
          no longer knows.
        </p>
      {/if}
      <p>
        {#if doomedDrafts === doomed.length}The drafts and what was made for them are deleted.
        {:else}What was made for them, such as torrents and screenshots, is deleted.{/if}
        {#if sent}NfoForge forgets which trackers they went to, so they cannot be sent to more. What is on the trackers
          and the releases' own files stay.
        {:else}The releases' own files stay.{/if}
      </p>
      <div class="flex justify-end gap-2">
        <!-- svelte-ignore a11y_autofocus (the safe button of a dialog) -->
        <Button variant="outline" autofocus onclick={() => (asking = null)}>Keep them</Button>
        <Button
          variant="destructive"
          disabled={busy}
          onclick={() =>
            each('Deleted', doomed, (row) =>
              draftIds.has(row.id) ? api.deleteDraft(profile, row.id) : api.deleteJob(profile, row.id),
            )}
        >
          Delete
        </Button>
      </div>
    </div>
  </Modal>
{/if}
