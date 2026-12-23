<script lang="ts">
  // The episodes TVDB lists, to find a number by its title. Fetched when it is opened, as a long show has thousands.
  import { Input } from '$lib/components/ui/input'
  import { api, type TvdbEpisode } from '$lib/api'
  import type { Release } from '$lib/release.svelte'

  let { release, seasons }: { release: Release; seasons: number[] } = $props()

  const uid = $props.id()
  const MOST = 100

  let open = $state(false)
  let list = $state.raw<TvdbEpisode[] | null>(null)
  let error = $state('')
  let search = $state('')

  const order = $derived(release.parts.episodes.details.order)
  const ready = $derived(['ready', 'needs_input', 'error'].includes(release.parts.episodes.state))
  $effect(() => {
    if (!open || !ready || !order) return
    let current = true
    error = ''
    api
      .draftEpisodes(release.profile, release.id)
      .then((found) => current && (list = found))
      .catch((err) => current && (error = err instanceof Error ? err.message : String(err)))
    return () => (current = false)
  })

  const holders = $derived(
    new Map(
      (release.parts.episodes.details.files ?? []).flatMap((file) =>
        file.episodes.map((n) => [`${file.season}.${n}`, file.file] as const),
      ),
    ),
  )
  const two = (n: number) => String(n).padStart(2, '0')
  const tag = (episode: TvdbEpisode) => `S${two(episode.season)}E${two(episode.episode)}`
  // without a search, the seasons this release is about
  const found = $derived.by(() => {
    const words = search.trim().toLowerCase()
    return (list ?? []).filter((episode) =>
      words
        ? `${tag(episode)} ${episode.name ?? ''} ${episode.aired ?? ''}`.toLowerCase().includes(words)
        : !seasons.length || seasons.includes(episode.season),
    )
  })
</script>

<details class="well rounded-md border" bind:open>
  <summary class="cursor-pointer px-3 py-2 text-sm font-medium">Look an episode up on TVDB</summary>
  <div class="space-y-2 border-t p-3">
    {#if error}
      <p class="text-destructive" role="alert">{error}</p>
    {:else if !list}
      <p class="text-muted-foreground">Loading…</p>
    {:else}
      <Input
        type="search"
        aria-label="Find an episode"
        aria-controls="{uid}-list"
        placeholder="a title, S01E02 or a date"
        bind:value={search}
      />
      <p class="text-xs text-muted-foreground" role="status">
        {found.length === 1 ? '1 episode' : `${found.length} episodes`}{found.length > MOST
          ? `, the first ${MOST} shown`
          : ''}
      </p>
      <!-- svelte-ignore a11y_no_noninteractive_tabindex (it scrolls, so it has to be reachable) -->
      <ul id="{uid}-list" class="max-h-72 overflow-y-auto text-sm" tabindex="0" aria-label="Episodes on TVDB">
        {#each found.slice(0, MOST) as episode (`${episode.season}.${episode.episode}`)}
          {const holder = $derived(holders.get(`${episode.season}.${episode.episode}`))}
          <li class="flex flex-wrap gap-x-3 border-b py-1 last:border-0">
            <span class="tabular-nums">{tag(episode)}</span>
            <span class="min-w-0 flex-1 basis-40 wrap-anywhere">{episode.name ?? 'No title'}</span>
            <span class="text-muted-foreground tabular-nums">{episode.aired ?? ''}</span>
            {#if holder}<span class="w-full font-mono text-xs break-all text-muted-foreground">{holder}</span>{/if}
          </li>
        {/each}
      </ul>
    {/if}
  </div>
</details>
