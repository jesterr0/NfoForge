<script lang="ts">
  // Looks for the title on TMDB: pick a result, or give the IDs. It searches for the file's own title when it opens.
  import { onMount } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type SearchResult } from '$lib/api'
  import type { Release } from '$lib/release.svelte'
  import { tmdbPage } from '$lib/tmdb'
  import IdEditor from './IdEditor.svelte'

  let {
    release,
    used = $bindable(false),
    onclose,
  }: {
    release: Release
    /** Something is typed in it. */
    used?: boolean
    onclose?: () => void
  } = $props()

  const match = $derived(release.parts.match.details)

  let query = $state('')
  let result = $state<SearchResult | null>(null)
  let error = $state('')
  let busy = $state(false)
  let idsUsed = $state(false)
  $effect(() => {
    used = Boolean(query) || idsUsed
  })

  // how long each movie runs, filled in after the results: it is what tells two of a kind apart
  const length = $derived(release.parts.input.details.length ?? null)
  let runtimes = $state<Record<string, number>>({})
  const isMovie = (item: SearchResult['results'][number]) => /movie/i.test(item.media_type)
  // credits and rounding take a minute or two
  const fits = (item: SearchResult['results'][number]) =>
    Boolean(length && isMovie(item) && Math.abs((runtimes[item.tmdb_id] ?? 0) - length.film) <= 2)

  async function time(found: SearchResult) {
    const movies = found.results.filter(isMovie)
    // the likeliest first, since not all are asked for
    movies.sort((a, b) => Number(b.preferred) - Number(a.preferred))
    if (!length || !movies.length) return
    const times = await api.runtimes(
      release.profile,
      movies.map((item) => item.tmdb_id),
    )
    if (result === found) runtimes = times
  }

  async function search() {
    busy = true
    error = ''
    try {
      result = await api.search(release.profile, release.request.path, query.trim() || undefined)
      // the results do without when it cannot be had
      time(result).catch(() => {})
    } catch (err) {
      result = null
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }
  onMount(() => void search())

  const page = (item: SearchResult['results'][number]) => tmdbPage(item.tmdb_id, isMovie(item))

  function pick(tmdb_id: string) {
    void release.change({ tmdb_id, imdb_id: null, tvdb_id: null, mal_id: null })
    onclose?.()
  }
</script>

<div class="well space-y-3 rounded-md border p-3">
  <form
    class="flex max-w-lg gap-2"
    onsubmit={(e) => {
      e.preventDefault()
      void search()
    }}
  >
    <Input
      aria-label="Title to search for"
      placeholder={result?.query
        ? `Searched for “${result.query}”. Another title, or a TMDB or IMDb link`
        : 'Title, or a TMDB or IMDb link'}
      bind:value={query}
    />
    <Button type="submit" variant="outline" disabled={busy}>{busy ? 'Searching…' : 'Search'}</Button>
  </form>
  {#if error}<p class="text-destructive" role="alert">{error}</p>{/if}
  {#if result?.results.length}
    {#if length && Object.keys(runtimes).length}
      <p class="text-muted-foreground">The file runs {Math.round(length.file)} minutes.</p>
    {/if}
    <ul class="well max-h-96 divide-y overflow-y-auto rounded-lg border" aria-label="TMDB results">
      {#each result.results as item (item.key)}
        <li class="flex items-center gap-3 px-3 py-2">
          {#if item.poster?.startsWith('https://')}
            <img
              src={item.poster}
              alt=""
              class="h-18 w-12 shrink-0 rounded bg-muted object-cover"
              width="48"
              height="72"
              loading="lazy"
              referrerpolicy="no-referrer"
            />
          {:else}<span class="h-18 w-12 shrink-0 rounded bg-muted"></span>{/if}
          <div class="min-w-0 flex-1">
            <p>
              <span class="font-medium">{item.title} ({item.year ?? '????'})</span>
              {#if item.preferred}<span class="ml-1 text-xs font-medium text-primary">closest match</span>{/if}
            </p>
            <p class="text-sm text-muted-foreground">
              {[item.media_type, item.original].filter(Boolean).join(' · ')} ·
              <a class="text-primary underline" href={page(item)} target="_blank" rel="noopener noreferrer">
                TMDB {item.tmdb_id}
              </a>
              {#if isMovie(item) && runtimes[item.tmdb_id]}
                · {runtimes[item.tmdb_id]} min
                {#if fits(item)}<span class="font-medium text-success">as long as the file</span>{/if}
              {/if}
            </p>
            {#if item.plot}<p class="line-clamp-1 text-sm">{item.plot}</p>{/if}
          </div>
          {#if item.tmdb_id === match.tmdb_id && onclose}
            <Button size="sm" variant="ghost" onclick={onclose}>
              Keep<span class="sr-only">{item.title} ({item.year ?? 'no year'})</span>
            </Button>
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
  <IdEditor {release} bind:used={idsUsed} {onclose} />
</div>
