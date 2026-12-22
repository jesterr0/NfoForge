<script lang="ts">
  // What can be done to several drafts at once: the same trackers or notes for all, approving them, or deleting them.
  import { SvelteSet } from 'svelte/reactivity'
  import { Button } from '$lib/components/ui/button'
  import { api, type DraftChanges, type DraftRow, type Tracker } from '$lib/api'
  import { textClass } from '$lib/form'
  import { title } from '$lib/jobs'
  import Modal from './Modal.svelte'

  let {
    profile,
    picked,
    onclear,
    reload,
  }: { profile: string; picked: DraftRow[]; onclear: () => void; reload: (quiet?: boolean) => void } = $props()

  let asking = $state<'change' | 'delete' | null>(null)
  let busy = $state(false)
  let done = $state('')
  /** Those it could not be done to, and why. */
  let left = $state<{ name: string; why: string }[]>([])

  const many = (n: number) => `${n} ${n === 1 ? 'release' : 'releases'}`

  async function each(what: string, act: (row: DraftRow) => Promise<unknown>) {
    busy = true
    done = ''
    left = []
    const rows = [...picked]
    // one after the other: each may set its release to work again
    for (const row of rows) {
      try {
        await act(row)
      } catch (err) {
        left.push({ name: row.summary.input_name || title(row), why: err instanceof Error ? err.message : String(err) })
      }
    }
    done = `${what} ${many(rows.length - left.length)}.`
    busy = false
    asking = null
    if (!left.length) onclear()
    reload(true)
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
    void each('Changed', (row) => api.changeDraft(profile, row.id, changes))
  }

  const approve = () =>
    each('Approved', async (row) => {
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

{#if picked.length || done}
  <div class="mb-3 space-y-2 rounded-lg border border-primary/50 bg-card p-3" role="group" aria-label="Picked releases">
    <div class="flex flex-wrap items-center gap-2">
      <p class="min-w-0 flex-1 basis-40" role="status">
        {busy ? 'Working…' : done || `${many(picked.length)} picked`}
      </p>
      {#if picked.length}
        <Button size="sm" variant="outline" disabled={busy} onclick={change}>Change…</Button>
        <Button size="sm" variant="outline" disabled={busy} onclick={approve}>Approve</Button>
        <Button size="sm" variant="outline" disabled={busy} onclick={() => (asking = 'delete')}>Delete…</Button>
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
      <ul class="space-y-1 text-sm" role="alert">
        {#each left as item, at (at)}
          <li class="wrap-anywhere"><span class="font-medium">{item.name}:</span> {item.why}</li>
        {/each}
      </ul>
    {/if}
  </div>
{/if}

{#if asking === 'change'}
  <Modal title="Change {many(picked.length)}" onclose={() => (asking = null)}>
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
        <Button type="submit" disabled={busy || nothing}>{busy ? 'Changing…' : `Change ${many(picked.length)}`}</Button>
      </div>
    </form>
  </Modal>
{:else if asking === 'delete'}
  <Modal title="Delete {many(picked.length)}?" onclose={() => (asking = null)}>
    <div class="space-y-4 p-4">
      <p>The drafts and what was made for them are deleted. The releases' own files stay.</p>
      <div class="flex justify-end gap-2">
        <!-- svelte-ignore a11y_autofocus (the safe button of a dialog) -->
        <Button variant="outline" autofocus onclick={() => (asking = null)}>Keep them</Button>
        <Button
          variant="destructive"
          disabled={busy}
          onclick={() => each('Deleted', (row) => api.deleteDraft(profile, row.id))}
        >
          Delete
        </Button>
      </div>
    </div>
  </Modal>
{/if}
