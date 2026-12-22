<script lang="ts">
  // The screenshots it goes with. Picking others is done on a grid of all that were made; nothing changes until the new
  // pick is used.
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type DraftChanges } from '$lib/api'
  import type { Release } from '$lib/release.svelte'
  import PathInput from '../PathInput.svelte'
  import ProgressBar from '../ProgressBar.svelte'
  import ShotStrip from '../ShotStrip.svelte'
  import PartCard from './PartCard.svelte'
  import PartProblem from './PartProblem.svelte'

  let { release }: { release: Release } = $props()

  const at = $derived(release.parts.screenshots)
  const shots = $derived(at.details)
  const images = $derived(shots.images ?? [])
  const url = (kind: 'picked' | 'candidates', name: string) =>
    api.draftFile(release.profile, release.id, kind, name, shots.made ?? 0)

  const summary = $derived(
    shots.enabled === false
      ? 'None'
      : images.length
        ? shots.comparison
          ? `${images.length / 2} comparisons`
          : `${images.length} picked${shots.candidates?.length ? ` of ${shots.candidates.length}` : ''}`
        : '',
  )

  let picks = $state<number[] | null>(null)
  const size = $derived(shots.comparison ? 2 : 1)
  const problem = $derived.by(() => {
    if (!picks) return ''
    const count = picks.length * size
    if (!count) return 'nothing picked'
    if (shots.minimum && count < shots.minimum) return `needs at least ${Math.ceil(shots.minimum / size)}`
    if (shots.maximum && count > shots.maximum) return `at most ${Math.floor(shots.maximum / size)} allowed`
    return ''
  })
  const toggle = (n: number) => (picks = picks!.includes(n) ? picks!.filter((p) => p !== n) : [...picks!, n])

  let more = $state(false)
  let folder = $state('')
  let source = $state('')
  let script = $state('')
  let count = $state('')
  function openMore() {
    more = !more
    folder = release.request.screenshot_dir ?? ''
    source = release.request.comparison_source ?? ''
    script = release.request.comparison_script ?? ''
    count = String(release.request.screenshot_count ?? shots.candidates?.length ?? '')
  }

  function set(changes: DraftChanges) {
    picks = null
    void release.change(changes)
  }
</script>

<PartCard title="Screenshots" states={[at.state]} {summary}>
  <PartProblem {release} part="screenshots" />

  {#if at.state === 'working' && release.view.progress}<ProgressBar progress={release.view.progress} />{/if}

  {#if picks && shots.candidates?.length}
    <div class="flex flex-wrap items-center gap-2 rounded-md border p-2">
      <span class={problem ? 'font-medium text-warning' : ''} aria-live="polite">
        {picks.length} picked{problem ? ` (${problem})` : ''}
      </span>
      <Button size="sm" disabled={Boolean(problem)} onclick={() => set({ picks: picks!.toSorted((a, b) => a - b) })}>
        Use these
      </Button>
      <Button size="sm" variant="outline" onclick={() => (picks = [...(shots.automatic ?? [])])}>Automatic pick</Button>
      <Button size="sm" variant="ghost" onclick={() => (picks = null)}>Cancel</Button>
    </div>
    <ol class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {#each shots.candidates as group, i (i)}
        {const n = i + 1}
        <li class="rounded-lg border-2 p-2 has-checked:border-success">
          <label class="block cursor-pointer space-y-1.5">
            <span class="flex items-center gap-2 font-medium">
              <input
                type="checkbox"
                class="size-4 accent-primary"
                checked={picks.includes(n)}
                onchange={() => toggle(n)}
              />
              {n}
              {#if shots.automatic?.includes(n)}
                <span class="text-xs font-normal text-muted-foreground">automatic pick</span>
              {/if}
            </span>
            <span class="grid auto-cols-fr grid-flow-col gap-1">
              {#each group as name (name)}
                <img
                  src={url('candidates', name)}
                  alt=""
                  loading="lazy"
                  class="aspect-video w-full rounded object-contain"
                />
              {/each}
            </span>
          </label>
          <span class="mt-1 flex gap-3 text-xs">
            {#each group as name, side (name)}
              <a class="text-primary hover:underline" href={url('candidates', name)} target="_blank" rel="noopener">
                Full size{group.length > 1 ? (side ? ', encode' : ', source') : ''}<span class="sr-only">, {n}</span>
              </a>
            {/each}
          </span>
        </li>
      {/each}
    </ol>
  {:else if shots.enabled === false}
    <p class="text-muted-foreground">
      {release.request.no_screenshots
        ? 'This release goes out without screenshots.'
        : 'Screenshots are turned off in the profile.'}
    </p>
  {:else if images.length}
    <ShotStrip shots={images.map((name) => ({ name, url: url('picked', name) }))} />
  {/if}

  {#if !picks}
    <div class="flex flex-wrap items-center gap-2">
      {#if shots.enabled !== false}
        {#if shots.candidates?.length}
          <Button size="sm" variant="outline" onclick={() => (picks = [...(shots.picks ?? [])])}>Pick others</Button>
          <Button size="sm" variant="outline" onclick={() => void release.redo('screenshots')}>Make new ones</Button>
        {/if}
        {#if release.request.picks.length}
          <Button size="sm" variant="ghost" onclick={() => set({ picks: null })}>Back to the automatic pick</Button>
        {/if}
      {/if}
      {#if shots.enabled !== false || release.request.no_screenshots}
        <Button
          size="sm"
          variant="outline"
          onclick={() => set({ no_screenshots: release.request.no_screenshots ? null : true })}
        >
          {release.request.no_screenshots ? 'Use screenshots' : 'Use none'}
        </Button>
      {/if}
      {#if !release.request.no_screenshots}
        <Button size="sm" variant="ghost" aria-expanded={more} onclick={openMore}>Where they come from</Button>
      {/if}
    </div>
  {/if}

  {#if more && !release.request.no_screenshots}
    <div class="grid gap-4 rounded-md border p-3">
      {#if !release.request.screenshot_dir && shots.enabled !== false}
        <form
          class="flex flex-wrap items-end gap-2"
          onsubmit={(e) => {
            e.preventDefault()
            // the numbers picked were of the old ones
            set({ screenshot_count: Number(count), picks: null })
          }}
        >
          <div class="space-y-1">
            <label for="shots-count" class="text-sm font-medium">How many to make</label>
            <Input id="shots-count" class="w-24" type="number" min="1" required bind:value={count} />
          </div>
          <Button type="submit" variant="outline">Make them</Button>
        </form>
      {/if}
      <form
        class="space-y-1"
        onsubmit={(e) => {
          e.preventDefault()
          set({ screenshot_dir: folder.trim() || null, picks: null })
        }}
      >
        <label for="shots-folder" class="text-sm font-medium">My own, from a folder on the server</label>
        <PathInput id="shots-folder" pick="folder" bind:value={folder} />
        <div class="flex gap-2 pt-1">
          <Button type="submit" size="sm" variant="outline" disabled={!folder.trim()}>Use this folder</Button>
          {#if release.request.screenshot_dir}
            <Button size="sm" variant="ghost" onclick={() => set({ screenshot_dir: null, picks: null })}>
              Make them from the video
            </Button>
          {/if}
        </div>
      </form>
      <form
        class="space-y-2"
        onsubmit={(e) => {
          e.preventDefault()
          set({ comparison_source: source.trim() || null, comparison_script: script.trim() || null, picks: null })
        }}
      >
        <div class="space-y-1">
          <label for="shots-source" class="text-sm font-medium">Compare with the source it was encoded from</label>
          <PathInput id="shots-source" pick="file" bind:value={source} />
        </div>
        {#if source.trim()}
          <div class="space-y-1">
            <label for="shots-script" class="text-sm font-medium">
              Encode script, for the crop and resize (optional)
            </label>
            <PathInput id="shots-script" pick="file" bind:value={script} />
          </div>
        {/if}
        <Button
          type="submit"
          size="sm"
          variant="outline"
          disabled={source.trim() === (release.request.comparison_source ?? '') &&
            script.trim() === (release.request.comparison_script ?? '')}
        >
          {source.trim() ? 'Make comparisons' : 'Make plain screenshots'}
        </Button>
      </form>
    </div>
  {/if}
</PartCard>
