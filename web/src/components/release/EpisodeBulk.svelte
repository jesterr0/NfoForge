<script lang="ts">
  // One season for all the files of a list, sent as one change. Their episodes stay, or are counted from a first one.
  import UndoIcon from '@lucide/svelte/icons/undo-2'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import type { DraftEpisode, EpisodeEdit } from '$lib/api'
  import { selectClass } from '$lib/form'
  import type { Release } from '$lib/release.svelte'

  let { release, files }: { release: Release; files: DraftEpisode[] } = $props()

  const uid = $props.id()
  let season = $state('')
  let first = $state('')
  let only = $state('')
  let problem = $state('')
  let wrong = $state<'season' | 'first' | null>(null)
  let seasonBox = $state<HTMLInputElement | null>(null)
  let firstBox = $state<HTMLInputElement | null>(null)

  const seasons = $derived([...new Set(files.flatMap((file) => file.season ?? []))].sort((a, b) => a - b))
  // a season that is gone from the list is not chosen any more
  const chosen = $derived(seasons.length > 1 && seasons.includes(Number(only)) ? only : '')
  const those = $derived(chosen ? files.filter((file) => file.season === Number(chosen)) : files)
  const given = $derived(files.filter((file) => release.request.episode_map[file.file]))
  const count = (n: number) => (n === 1 ? '1 file' : `${n} files`)

  function refuse(box: 'season' | 'first', why: string) {
    wrong = box
    problem = why
    ;(box === 'season' ? seasonBox : firstBox)?.focus()
  }
  function clear() {
    wrong = null
    problem = ''
  }

  async function send(edits: Record<string, EpisodeEdit | null>) {
    clear()
    try {
      await release.setEpisodes(edits)
      season = first = only = ''
    } catch (err) {
      problem = err instanceof Error ? err.message : String(err)
    }
  }

  function submit(e: SubmitEvent) {
    e.preventDefault()
    if (!/^\d+$/.test(season.trim())) return refuse('season', 'Give a season as a number; 0 is for specials.')
    if (first.trim() && !/^\d+$/.test(first.trim())) return refuse('first', 'The first episode is a number.')
    const without = those.filter((file) => !file.episodes.length).length
    if (!first.trim() && without) {
      return refuse(
        'first',
        `${count(without)} ${without === 1 ? 'has' : 'have'} no episode. Give the first one to number them from.`,
      )
    }
    let next = Number(first)
    const edits: Record<string, EpisodeEdit> = {}
    for (const file of those) {
      // a file with several episodes takes as many again
      const episodes = first.trim() ? Array.from({ length: file.episodes.length || 1 }, () => next++) : file.episodes
      edits[file.file] = { season: Number(season), episodes }
    }
    void send(edits)
  }
</script>

<form class="well space-y-2 rounded-md border p-3" aria-labelledby="{uid}-title" novalidate onsubmit={submit}>
  <p id="{uid}-title" class="text-sm font-medium">Set all {files.length} files listed here</p>
  <div class="flex flex-wrap items-end gap-3">
    {#if seasons.length > 1}
      <div>
        <label for="{uid}-only" class="mb-1 block text-sm">Which files</label>
        <select id="{uid}-only" class={selectClass} value={chosen} onchange={(e) => (only = e.currentTarget.value)}>
          <option value="">All of them</option>
          {#each seasons as each (each)}<option value={String(each)}>Those of season {each}</option>{/each}
        </select>
      </div>
    {/if}
    <div>
      <label for="{uid}-season" class="mb-1 block text-sm">Season</label>
      <Input
        id="{uid}-season"
        class="w-20 tabular-nums"
        inputmode="numeric"
        autocomplete="off"
        aria-describedby={wrong === 'season' ? `${uid}-problem` : undefined}
        aria-invalid={wrong === 'season' ? 'true' : undefined}
        bind:ref={seasonBox}
        bind:value={season}
        oninput={clear}
      />
    </div>
    <div>
      <label for="{uid}-first" class="mb-1 block text-sm">First episode</label>
      <Input
        id="{uid}-first"
        class="w-24 tabular-nums"
        inputmode="numeric"
        autocomplete="off"
        aria-describedby={wrong === 'first' ? `${uid}-about ${uid}-problem` : `${uid}-about`}
        aria-invalid={wrong === 'first' ? 'true' : undefined}
        bind:ref={firstBox}
        bind:value={first}
        oninput={clear}
      />
    </div>
    <Button type="submit" variant="outline" disabled={release.saving > 0}>Set {count(those.length)}</Button>
    {#if given.length > 1}
      <Button
        type="button"
        variant="ghost"
        disabled={release.saving > 0}
        onclick={() => void send(Object.fromEntries(given.map((file) => [file.file, null])))}
      >
        <UndoIcon />Back to how they were matched
      </Button>
    {/if}
  </div>
  <p id="{uid}-about" class="text-xs text-muted-foreground">
    Without a first episode, each file keeps the episode it has. With one, they are numbered from it in this order.
  </p>
  {#if problem}<p id="{uid}-problem" class="text-xs text-destructive" role="alert">{problem}</p>{/if}
</form>
