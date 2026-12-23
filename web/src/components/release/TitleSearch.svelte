<script lang="ts">
  // Looks for the title on TMDB: pick a result, or give the IDs. It searches for the file's own title when it opens.
  import { onMount } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type SearchResult } from '$lib/api'
  import type { Release } from '$lib/release.svelte'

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

  const uid = $props.id()
  const match = $derived(release.parts.match.details)

  let query = $state('')
  let result = $state<SearchResult | null>(null)
  let error = $state('')
  let busy = $state(false)
  let imdb = $state('')
  let tvdb = $state('')
  let mal = $state('')
  $effect(() => {
    used = Boolean(query || imdb || tvdb || mal)
  })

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
  onMount(() => void search())

  // by its page on TMDB, since a movie and a series can have the same number
  const page = (item: SearchResult['results'][number]) =>
    `https://www.themoviedb.org/${/movie/i.test(item.media_type) ? 'movie' : 'tv'}/${item.tmdb_id}`

  function pick(tmdb_id: string) {
    void release.change({ tmdb_id, imdb_id: null, tvdb_id: null, mal_id: null })
    onclose?.()
  }

  function useIds() {
    void release.change({
      imdb_id: imdb.trim() || release.request.imdb_id,
      tvdb_id: tvdb.trim() || release.request.tvdb_id,
      mal_id: mal.trim() || release.request.mal_id,
    })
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
      placeholder={result?.query ? `Searched for “${result.query}”. Another title` : 'Title'}
      bind:value={query}
    />
    <Button type="submit" variant="outline" disabled={busy}>{busy ? 'Searching…' : 'Search'}</Button>
  </form>
  {#if error}<p class="text-destructive" role="alert">{error}</p>{/if}
  {#if result?.results.length}
    <ul class="well max-h-72 divide-y overflow-y-auto rounded-lg border" aria-label="TMDB results">
      {#each result.results as item (item.key)}
        <li class="flex items-center gap-3 px-3 py-2">
          <span class="min-w-0 flex-1">
            {item.title} ({item.year ?? '????'})
            <span class="text-muted-foreground">· {item.media_type}</span>
            {#if item.preferred}<span class="ml-1 text-xs font-medium text-primary">closest match</span>{/if}
          </span>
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
  <form
    class="flex flex-wrap items-end gap-2"
    onsubmit={(e) => {
      e.preventDefault()
      useIds()
    }}
  >
    <div class="space-y-1">
      <label for="{uid}-imdb" class="text-sm">IMDb ID</label>
      <Input id="{uid}-imdb" class="w-36" placeholder={match.imdb_id || 'tt…'} bind:value={imdb} />
    </div>
    <div class="space-y-1">
      <label for="{uid}-tvdb" class="text-sm">TVDB ID</label>
      <Input id="{uid}-tvdb" class="w-36" placeholder={match.tvdb_id || ''} bind:value={tvdb} />
    </div>
    <div class="space-y-1">
      <label for="{uid}-mal" class="text-sm">MyAnimeList ID</label>
      <Input id="{uid}-mal" class="w-36" placeholder={match.mal_id || 'for anime'} bind:value={mal} />
    </div>
    <Button type="submit" variant="outline" disabled={!imdb.trim() && !tvdb.trim() && !mal.trim()}>
      Use these IDs
    </Button>
  </form>
</div>
