<script lang="ts">
  // Which episode each file is. Only for a series. Every file can be changed; those to look at come with the reason.
  import UndoIcon from '@lucide/svelte/icons/undo-2'
  import { Button } from '$lib/components/ui/button'
  import { selectClass } from '$lib/form'
  import type { Release } from '$lib/release.svelte'
  import EpisodeLookup from './EpisodeLookup.svelte'
  import EpisodeTable from './EpisodeTable.svelte'
  import Fold from './Fold.svelte'
  import PartNotes from './PartNotes.svelte'

  let { release }: { release: Release } = $props()

  /** With more files than this, only those to look at are listed at first. */
  const MANY = 15

  const at = $derived(release.parts.episodes)
  const files = $derived(at.details.files ?? [])
  const orders = $derived(at.details.orders ?? [])
  const problems = $derived(release.oddEpisodes)
  // what is asked about them is at the top of the page
  const asks = $derived(release.needsYou.includes('episodes'))
  const seasons = $derived([...new Set(files.flatMap((file) => file.season ?? []))].sort((a, b) => a - b))

  const notes = $derived(at.details.notes ?? [])
  let all = $state<boolean | null>(null)
  const everything = $derived(all ?? (files.length <= MANY || !problems.length))
  const shown = $derived(everything ? files : problems)

  const alike = $derived(at.details.title_match ?? 75)
  const alikes = $derived([...new Set([60, 75, 85, 95, ...(alike ? [alike] : [])])].sort((a, b) => a - b))

  const summary = $derived.by(() => {
    if (!files.length) return ''
    const count = files.length === 1 ? '1 file' : `${files.length} files`
    if (!seasons.length) return count
    if (seasons.length === 1) return `${count} of season ${seasons[0]}`
    return `${count} of seasons ${seasons[0]} to ${seasons.at(-1)}`
  })
</script>

{#snippet origin(id: string, given: boolean, otherwise: string, back: () => void)}
  <span class="flex h-6 items-center gap-1 text-xs text-muted-foreground">
    <span {id}>{given ? 'set by you' : otherwise}</span>
    {#if given}
      <Button variant="ghost" size="icon-xs" title="Back to automatic" aria-label="Back to automatic" onclick={back}>
        <UndoIcon />
      </Button>
    {/if}
  </span>
{/snippet}

<Fold
  id="episodes"
  title="Episodes"
  {summary}
  given={Boolean(
    Object.keys(release.request.episode_map).length ||
    release.request.episode_order ||
    release.request.episode_format ||
    release.request.title_match !== null,
  )}
  warning={problems.length || notes.length ? `${problems.length + notes.length} to check` : ''}
  attention={!asks && (notes.length > 0 || problems.some((file) => file.problem === 'title'))}
  dim={at.state === 'stale' || at.state === 'working'}
>
  <PartNotes {notes} />
  {#if files.length && !orders.length}
    <p class="text-sm text-muted-foreground">TVDB lists no episodes for this show, so none has a title of its own.</p>
  {/if}

  {#if files.length}
    <div class="grid gap-x-4 gap-y-2 sm:grid-cols-2">
      {#if orders.length}
        <div>
          <label for="episodes-order" class="mb-1 block text-sm font-medium">Numbered in</label>
          <select
            id="episodes-order"
            class={selectClass}
            aria-describedby="from-order"
            value={at.details.order}
            onchange={(e) => void release.change({ episode_order: e.currentTarget.value })}
          >
            {#each orders as order (order.value)}
              <option value={order.value}>{order.label} ({order.fit})</option>
            {/each}
          </select>
          {@render origin(
            'from-order',
            release.request.episode_order !== null,
            'fits the files best',
            () => void release.change({ episode_order: null }),
          )}
        </div>
      {/if}
      <div>
        <label for="episodes-format" class="mb-1 block text-sm font-medium">Named as</label>
        <select
          id="episodes-format"
          class={selectClass}
          aria-describedby="from-format"
          value={at.details.format}
          onchange={(e) => void release.change({ episode_format: e.currentTarget.value })}
        >
          {#each release.options?.episode_formats ?? [] as format (format.value)}
            <option value={format.value}>{format.label}</option>
          {/each}
        </select>
        {@render origin(
          'from-format',
          release.request.episode_format !== null,
          'follows the numbering',
          () => void release.change({ episode_format: null }),
        )}
      </div>
      {#if orders.length}
        <div>
          <label for="episodes-alike" class="mb-1 block text-sm font-medium">Match by episode title</label>
          <select
            id="episodes-alike"
            class={selectClass}
            aria-describedby="about-alike from-alike"
            value={alike}
            onchange={(e) => void release.change({ title_match: Number(e.currentTarget.value) })}
          >
            <option value={0}>Not at all</option>
            {#each alikes as percent (percent)}<option value={percent}>When {percent}% alike</option>{/each}
          </select>
          <p id="about-alike" class="mt-1 text-xs text-muted-foreground">
            For a file whose numbers are missing or not listed.
          </p>
          {@render origin(
            'from-alike',
            release.request.title_match !== null,
            'the usual',
            () => void release.change({ title_match: null }),
          )}
        </div>
      {/if}
    </div>

    <EpisodeTable {release} files={shown} label="Episodes" />
    {#if problems.length && problems.length < files.length}
      <Button size="sm" variant="outline" onclick={() => (all = !everything)}>
        {everything ? `Show only the ${problems.length} to check` : `Show all ${files.length} files`}
      </Button>
    {/if}
    {#if orders.length}<EpisodeLookup {release} {seasons} />{/if}
  {/if}
</Fold>
