<script lang="ts">
  // Which episode each file is. Only for a series. Every file can be changed; those to look at come with the reason.
  import UndoIcon from '@lucide/svelte/icons/undo-2'
  import { Button } from '$lib/components/ui/button'
  import { selectClass } from '$lib/form'
  import type { Release } from '$lib/release.svelte'
  import EpisodeLookup from './EpisodeLookup.svelte'
  import EpisodeRow from './EpisodeRow.svelte'
  import PartCard from './PartCard.svelte'
  import PartNotes from './PartNotes.svelte'
  import PartProblem from './PartProblem.svelte'

  let { release }: { release: Release } = $props()

  /** With more files than this, only those to look at are listed at first. */
  const MANY = 15

  const at = $derived(release.parts.episodes)
  const files = $derived(at.details.files ?? [])
  const orders = $derived(at.details.orders ?? [])
  // with no list to hold them against, "not listed" says nothing about one file
  const problems = $derived(files.filter((file) => file.problem && (orders.length || file.problem !== 'unlisted')))
  const unmatched = $derived(files.filter((file) => file.problem === 'unmatched').length)
  const seasons = $derived([...new Set(files.flatMap((file) => file.season ?? []))].sort((a, b) => a - b))

  const notes = $derived(at.details.notes ?? [])
  let all = $state<boolean | null>(null)
  const everything = $derived(all ?? (files.length <= MANY || !problems.length))
  const shown = $derived(everything ? files : problems)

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

<PartCard
  title="Episodes"
  states={[at.state]}
  {summary}
  warning={problems.length || notes.length ? `${problems.length + notes.length} to check` : ''}
  attention={notes.length > 0 || problems.some((file) => file.problem === 'title')}
>
  <PartProblem {release} part="episodes" asks={false} />
  {#if at.state === 'needs_input' && unmatched}
    <p class="font-medium">
      {unmatched === 1
        ? 'One file has no episode yet. Give it a season and an episode.'
        : `${unmatched} files have no episode yet. Give each a season and an episode.`}
    </p>
  {/if}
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
    </div>

    <div class="@container space-y-2">
      <!-- svelte-ignore a11y_no_noninteractive_tabindex (it scrolls, so it has to be reachable) -->
      <div class="max-h-[32rem] overflow-auto rounded-md border" tabindex="0" role="region" aria-label="Episodes">
        <table class="w-full text-left text-sm @max-2xl:block">
          <thead class="sticky top-0 z-10 border-b bg-card text-muted-foreground @max-2xl:hidden">
            <tr>
              <th scope="col" class="px-3 py-1.5 font-medium">File</th>
              <th scope="col" class="px-2 py-1.5 font-medium">Season</th>
              <th scope="col" class="px-2 py-1.5 font-medium">Episodes</th>
              <th scope="col" class="w-2/5 px-3 py-1.5 font-medium">Title</th>
            </tr>
          </thead>
          <tbody class="@max-2xl:block">
            {#each shown as file (file.file)}
              <EpisodeRow
                {release}
                {file}
                season={seasons.length === 1 ? seasons[0] : null}
                listed={orders.length > 0}
              />
            {/each}
          </tbody>
        </table>
      </div>
      <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
        {#if problems.length && problems.length < files.length}
          <Button size="sm" variant="outline" onclick={() => (all = !everything)}>
            {everything ? `Show only the ${problems.length} to check` : `Show all ${files.length} files`}
          </Button>
        {/if}
        <span>A file with several episodes takes 1-2 or 1,3.</span>
      </div>
    </div>
    {#if orders.length}<EpisodeLookup {release} {seasons} />{/if}
  {/if}
</PartCard>
