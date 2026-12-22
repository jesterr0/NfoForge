<script lang="ts">
  // `nfoforge search`: what TMDB matches a release, and the one an upload would take.
  import * as Card from '$lib/components/ui/card'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type SearchResult } from '$lib/api'

  let { name }: { name: string } = $props()

  let path = $state('')
  let query = $state('')
  let result = $state<SearchResult | null>(null)
  let error = $state('')
  let busy = $state(false)

  async function search(e: SubmitEvent) {
    e.preventDefault()
    busy = true
    error = ''
    try {
      result = await api.search(name, path.trim(), query.trim() || undefined)
    } catch (err) {
      result = null
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }
</script>

<Card.Root>
  <Card.Header>
    <Card.Title>Search TMDB</Card.Title>
    <Card.Description>
      For a release on the server. The title is read from its name unless you give one.
    </Card.Description>
  </Card.Header>
  <Card.Content class="space-y-4">
    <form class="grid gap-3" onsubmit={search}>
      <div class="space-y-1.5">
        <label for="search-path" class="text-sm font-medium">Path on the server</label>
        <Input
          id="search-path"
          class="font-mono"
          placeholder="/data/The.Movie.2024.1080p.BluRay.x264-GRP.mkv"
          required
          bind:value={path}
        />
      </div>
      <div class="space-y-1.5">
        <label for="search-query" class="text-sm font-medium">Title (optional)</label>
        <Input id="search-query" placeholder="The Movie 2024" bind:value={query} />
      </div>
      <div><Button type="submit" disabled={busy}>{busy ? 'Searching…' : 'Search'}</Button></div>
    </form>
    {#if error}<p class="text-destructive" role="alert">{error}</p>{/if}
    {#if result}
      <p class="text-muted-foreground">Results for “{result.query}”:</p>
      {#if result.results.length === 0}
        <p>None.</p>
      {:else}
        <ul class="divide-y rounded-lg border">
          {#each result.results as item (item.key)}
            <li class={['flex items-baseline gap-3 px-3 py-2', item.preferred && 'bg-accent']}>
              <span class="w-20 shrink-0 font-mono text-muted-foreground">{item.tmdb_id}</span>
              <span class="flex-1">
                {item.title} ({item.year ?? '????'})
                <span class="text-muted-foreground">· {item.media_type}</span>
              </span>
              {#if item.preferred}<span class="text-xs font-medium text-primary">closest match</span>{/if}
            </li>
          {/each}
        </ul>
      {/if}
    {/if}
  </Card.Content>
</Card.Root>
