<script lang="ts">
  // What TMDB matches the release, before the run asks: pick one to use it, or search by another title.
  import SearchIcon from '@lucide/svelte/icons/search'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type SearchResult } from '$lib/api'

  let { name, path, tmdb = $bindable() }: { name: string; path: string; tmdb: string } = $props()

  let query = $state('')
  let result = $state<SearchResult | null>(null)
  let searched = $state('')
  let picked = $state('')
  let error = $state('')
  let busy = $state(false)

  // another release: its results are not these, and nor is the match picked from them
  $effect(() => {
    if (searched && path.trim() !== searched) {
      if (tmdb === picked) tmdb = ''
      searched = picked = query = error = ''
      result = null
    }
  })

  async function search() {
    const asked = path.trim()
    busy = true
    error = ''
    try {
      const found = await api.search(name, asked, query.trim() || undefined)
      if (path.trim() !== asked) return
      result = found
      searched = asked
    } catch (err) {
      result = null
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }

  function pick(id: string) {
    tmdb = picked = id
  }
</script>

<div class="space-y-2">
  <Button type="button" variant="outline" size="sm" disabled={busy || !path.trim()} onclick={search}>
    <SearchIcon />{busy ? 'Searching…' : 'Check the TMDB match'}
  </Button>
  {#if error}<p class="text-destructive" role="alert">{error}</p>{/if}
  {#if result || error}
    <div class="flex max-w-md gap-2">
      <Input
        aria-label="Search by another title"
        placeholder={result?.query ? `Not “${result.query}”? Another title` : 'Another title'}
        bind:value={query}
        onkeydown={(e) => {
          if (e.key !== 'Enter') return
          e.preventDefault() // not the upload form's Start
          search()
        }}
      />
      <Button type="button" variant="outline" disabled={busy} onclick={search}>Search</Button>
    </div>
  {/if}
  {#if result}
    {#if result.results.length}
      <fieldset class="max-h-72 divide-y overflow-y-auto rounded-lg border">
        <legend class="sr-only">TMDB matches</legend>
        {#each result.results as item (item.key)}
          <label class="flex items-baseline gap-3 px-3 py-2 hover:bg-accent has-checked:bg-accent">
            <input
              type="radio"
              name="tmdb-match"
              class="accent-primary"
              value={item.tmdb_id}
              checked={tmdb === item.tmdb_id}
              onchange={() => pick(item.tmdb_id)}
            />
            <span class="flex-1">
              {item.title} ({item.year ?? '????'})
              <span class="text-muted-foreground">· {item.media_type}</span>
            </span>
            {#if item.preferred}<span class="text-xs font-medium text-primary">closest match</span>{/if}
            <span class="font-mono text-xs text-muted-foreground">{item.tmdb_id}</span>
          </label>
        {/each}
      </fieldset>
    {:else}
      <p class="text-muted-foreground">TMDB has nothing for “{result.query}”.</p>
    {/if}
  {/if}
</div>
