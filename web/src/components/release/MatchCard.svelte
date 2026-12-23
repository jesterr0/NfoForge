<script lang="ts">
  // What the release is: its TMDB match, changed by picking another result or giving an ID. Also what is asked while
  // its files are read (a disc's playlist, an input plugin's questions).
  import RefreshCwIcon from '@lucide/svelte/icons/refresh-cw'
  import SearchIcon from '@lucide/svelte/icons/search'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type SearchResult } from '$lib/api'
  import { selectClass } from '$lib/form'
  import type { Release } from '$lib/release.svelte'
  import PairList from '../PairList.svelte'
  import PartCard from './PartCard.svelte'
  import PartProblem from './PartProblem.svelte'

  let { release }: { release: Release } = $props()

  const input = $derived(release.parts.input)
  const at = $derived(release.parts.match)
  const pairs = $derived(input.details.pairs ?? [])
  const match = $derived(at.details)
  const title = $derived(match.title ? `${match.title}${match.year ? ` (${match.year})` : ''}` : '')
  const given = $derived(Boolean(release.request.tmdb_id || release.request.imdb_id || release.request.tvdb_id))

  // only addresses made here or by TMDB, and only of the shape they should have
  const links = $derived([
    {
      label: 'TMDB',
      id: match.tmdb_id,
      url: `https://www.themoviedb.org/${release.series ? 'tv' : 'movie'}/${match.tmdb_id}`,
    },
    { label: 'IMDb', id: match.imdb_id, url: `https://www.imdb.com/title/${match.imdb_id}/` },
    { label: 'TVDB', id: match.tvdb_id, url: `https://www.thetvdb.com/dereferrer/series/${match.tvdb_id}` },
    { label: 'MAL', id: match.mal_id, url: `https://myanimelist.net/anime/${match.mal_id}` },
  ])
  const poster = $derived(match.poster_url?.startsWith('https://') ? match.poster_url : null)

  const titles = $derived(match.alt_titles ?? [])
  // the regions TMDB lists it for, short enough for a line
  const regions = (countries: string[]) =>
    countries.length > 3 ? `${countries.slice(0, 3).join(', ')} +${countries.length - 3}` : countries.join(', ')
  // one given elsewhere that TMDB does not list
  const unlisted = $derived(
    release.request.alt_title && !titles.some((item) => item.title === release.request.alt_title)
      ? release.request.alt_title
      : null,
  )

  let changing = $state(false)
  let query = $state('')
  let result = $state<SearchResult | null>(null)
  let error = $state('')
  let busy = $state(false)
  let imdb = $state('')
  let tvdb = $state('')

  async function search() {
    busy = true
    error = ''
    try {
      result = await api.search(release.profile, release.request.path, query.trim() || undefined)
    } catch (err) {
      result = null
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }

  function change() {
    changing = !changing
    if (changing && !result) void search()
  }

  // by its page on TMDB, since a movie and a series can have the same number
  const page = (item: SearchResult['results'][number]) =>
    `https://www.themoviedb.org/${/movie/i.test(item.media_type) ? 'movie' : 'tv'}/${item.tmdb_id}`

  function pick(tmdb: string | null) {
    changing = false
    imdb = tvdb = ''
    void release.change({ tmdb_id: tmdb, imdb_id: null, tvdb_id: null })
  }

  function useIds() {
    const ids = { imdb_id: imdb.trim() || release.request.imdb_id, tvdb_id: tvdb.trim() || release.request.tvdb_id }
    changing = false
    void release.change(ids)
  }
</script>

<PartCard title="Match" states={[input.state, at.state]} summary={title || release.view.name}>
  <PartProblem {release} part="input" />
  <!-- with the question they are in it -->
  {#if pairs.length && input.state === 'error'}
    <PairList {pairs} {release} />
  {:else if pairs.length && !input.question}
    <details class="rounded-md border">
      <summary class="cursor-pointer rounded-md px-3 py-2 font-medium hover:bg-accent"> Sources and encodes </summary>
      <div class="border-t p-3"><PairList {pairs} {release} /></div>
    </details>
  {/if}
  <PartProblem {release} part="match" />

  {#if title}
    <div class="flex gap-4">
      {#if poster}
        <img
          src={poster}
          alt=""
          class="h-36 w-24 shrink-0 rounded bg-muted object-cover"
          width="96"
          height="144"
          loading="lazy"
          referrerpolicy="no-referrer"
        />
      {/if}
      <div class="min-w-0 space-y-1.5">
        <p class="text-base font-semibold">{title}</p>
        <p class="text-muted-foreground">
          {[match.media_type, match.original_title !== match.title && match.original_title, match.genres?.join(', ')]
            .filter(Boolean)
            .join(' · ')}
        </p>
        {#if match.plot}<p class="line-clamp-3 max-w-prose">{match.plot}</p>{/if}
        <p class="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {#each links as link (link.label)}
            {#if link.id}
              <a class="text-primary hover:underline" href={link.url} target="_blank" rel="noopener noreferrer">
                {link.label}
                {link.id}
              </a>
            {/if}
          {/each}
        </p>
      </div>
    </div>
  {/if}

  {#if titles.length || unlisted}
    <div class="max-w-lg space-y-1">
      <label for="match-title" class="text-sm font-medium">Title to use</label>
      <select
        id="match-title"
        class={selectClass}
        value={release.request.alt_title ?? ''}
        onchange={(e) => void release.change({ alt_title: e.currentTarget.value || null })}
      >
        <option value="">{match.tmdb_title || 'The usual one'} (TMDB's own)</option>
        {#if unlisted}<option value={unlisted}>{unlisted}</option>{/if}
        {#each titles as item (item.title)}
          <option value={item.title}>
            {item.title}{item.countries.length || item.type
              ? ` (${[regions(item.countries), item.type].filter(Boolean).join(', ')})`
              : ''}
          </option>
        {/each}
      </select>
    </div>
  {/if}

  {#if (input.details.playlists?.length ?? 0) > 1 && input.details.playlist && !input.question}
    <div class="max-w-lg space-y-1">
      <label for="match-playlist" class="text-sm font-medium">Playlist of the disc</label>
      <select
        id="match-playlist"
        class={selectClass}
        value={input.details.playlist}
        onchange={(e) => void release.change({ playlist: e.currentTarget.value })}
      >
        {#each input.details.playlists ?? [] as item (item.value)}<option value={item.value}>
            {item.label}
          </option>{/each}
      </select>
    </div>
  {/if}

  {#if !input.question}
    <div class="flex flex-wrap items-center gap-2">
      <Button variant="outline" size="sm" aria-expanded={changing} onclick={change}>
        <SearchIcon />{title ? 'Not this one' : 'Find it on TMDB'}
      </Button>
      {#if title && at.state === 'ready'}
        <Button variant="outline" size="sm" disabled={release.saving > 0} onclick={() => void release.redo('match')}>
          <RefreshCwIcon />Refresh metadata
        </Button>
      {/if}
      {#if match.known_by && title}
        <span class="text-sm text-muted-foreground">{match.known_by} has it as this.</span>
      {/if}
      {#if given}
        <span class="text-sm text-muted-foreground">Set by you.</span>
        <Button variant="ghost" size="sm" onclick={() => pick(null)}>Match it from the file name again</Button>
      {/if}
    </div>
  {/if}

  {#if changing}
    <div class="space-y-3 rounded-md border p-3">
      <form
        class="flex max-w-lg gap-2"
        onsubmit={(e) => {
          e.preventDefault()
          void search()
        }}
      >
        <Input
          aria-label="Title to search for"
          placeholder={result?.query ? `Searched for “${result.query}”. Another title` : 'Title'}
          bind:value={query}
        />
        <Button type="submit" variant="outline" disabled={busy}>{busy ? 'Searching…' : 'Search'}</Button>
      </form>
      {#if error}<p class="text-destructive" role="alert">{error}</p>{/if}
      {#if result?.results.length}
        <ul class="max-h-72 divide-y overflow-y-auto rounded-lg border" aria-label="TMDB results">
          {#each result.results as item (item.key)}
            <li class="flex items-center gap-3 px-3 py-2">
              <span class="min-w-0 flex-1">
                {item.title} ({item.year ?? '????'})
                <span class="text-muted-foreground">· {item.media_type}</span>
                {#if item.preferred}<span class="ml-1 text-xs font-medium text-primary">closest match</span>{/if}
              </span>
              {#if item.tmdb_id === match.tmdb_id}
                <span class="text-xs text-muted-foreground">in use</span>
              {:else}
                <Button size="sm" variant="outline" onclick={() => pick(page(item))}>
                  Use<span class="sr-only">{item.title} ({item.year ?? 'no year'})</span>
                </Button>
              {/if}
            </li>
          {/each}
        </ul>
      {:else if result && !busy}
        <p class="text-muted-foreground">TMDB has nothing for “{result.query}”.</p>
      {/if}
      <form
        class="flex flex-wrap items-end gap-2"
        onsubmit={(e) => {
          e.preventDefault()
          useIds()
        }}
      >
        <div class="space-y-1">
          <label for="match-imdb" class="text-sm">IMDb ID</label>
          <Input id="match-imdb" class="w-36" placeholder={match.imdb_id || 'tt…'} bind:value={imdb} />
        </div>
        <div class="space-y-1">
          <label for="match-tvdb" class="text-sm">TVDB ID</label>
          <Input id="match-tvdb" class="w-36" placeholder={match.tvdb_id || ''} bind:value={tvdb} />
        </div>
        <Button type="submit" variant="outline" disabled={!imdb.trim() && !tvdb.trim()}>Use these IDs</Button>
      </form>
    </div>
  {/if}
</PartCard>
