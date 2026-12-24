<script lang="ts">
  // The IDs a release is sent with, as they are now, to correct or fill in. One left empty is worked out by itself. An
  // IMDb ID that TMDB has on another title is asked about: it may be the right title, or TMDB may be wrong.
  import { untrack } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type SearchResult } from '$lib/api'
  import type { Release } from '$lib/release.svelte'
  import { tmdbPage } from '$lib/tmdb'

  let {
    release,
    used = $bindable(false),
    onclose,
  }: {
    release: Release
    /** Something in it was changed. */
    used?: boolean
    onclose?: () => void
  } = $props()

  const FIELDS = [
    { key: 'tmdb_id', label: 'TMDB ID or link', empty: 'number or link' },
    { key: 'imdb_id', label: 'IMDb ID or link', empty: 'tt…' },
    { key: 'tvdb_id', label: 'TVDB ID', empty: 'automatic' },
    { key: 'mal_id', label: 'MyAnimeList ID', empty: 'for anime' },
  ] as const
  type Ids = Record<(typeof FIELDS)[number]['key'], string>

  const uid = $props.id()
  const match = $derived(release.parts.match.details)
  const known = $derived<Ids>({
    tmdb_id: match.tmdb_id ?? '',
    imdb_id: match.imdb_id ?? '',
    tvdb_id: match.tvdb_id ?? '',
    mal_id: match.mal_id ?? '',
  })

  let ids = $state<Ids>(untrack(() => ({ ...known })))
  let busy = $state(false)
  let error = $state('')
  let other = $state<SearchResult['results'][number] | null>(null)

  const changed = $derived(FIELDS.filter(({ key }) => ids[key].trim() !== known[key]).map(({ key }) => key))
  // what is known now changes when the title is looked up again: the boxes nobody touched follow it
  let before = untrack(() => known)
  $effect(() => {
    const now = known
    untrack(() => {
      for (const { key } of FIELDS) if (ids[key] === before[key]) ids[key] = now[key]
      before = now
    })
  })
  $effect(() => {
    used = changed.length > 0
  })

  const named = (item: { title: string; year?: string | number | null }) =>
    `${item.title}${item.year ? ` (${item.year})` : ''}`

  /** Uses what is typed: only what was changed is set by hand, on top of what was before. */
  function save() {
    const given = (key: keyof Ids) => ids[key].trim() || null
    const retitled = changed.includes('tmdb_id')
    // the others belong to the title it was
    const rest = (key: keyof Ids) =>
      changed.includes(key) ? given(key) : retitled ? null : (release.request[key] ?? null)
    void release.change({
      tmdb_id: retitled
        ? given('tmdb_id')
        : changed.includes('imdb_id') && ids.imdb_id.trim() && known.tmdb_id
          ? // held to this title, or its new IMDb ID would pick the one it is on
            tmdbPage(known.tmdb_id, !release.series)
          : (release.request.tmdb_id ?? null),
      imdb_id: rest('imdb_id'),
      tvdb_id: rest('tvdb_id'),
      mal_id: rest('mal_id'),
    })
    onclose?.()
  }

  /** The title the IMDb ID is on, instead of this one. */
  function switchTo(item: SearchResult['results'][number]) {
    void release.change({
      tmdb_id: tmdbPage(item.tmdb_id, /movie/i.test(item.media_type)),
      imdb_id: ids.imdb_id.trim(),
      tvdb_id: changed.includes('tvdb_id') ? ids.tvdb_id.trim() || null : null,
      mal_id: changed.includes('mal_id') ? ids.mal_id.trim() || null : null,
    })
    onclose?.()
  }

  async function check() {
    error = ''
    other = null
    const typed = ids.imdb_id.trim()
    // with a TMDB ID given as well, both are meant; with no title yet, the ID finds it
    if (!changed.includes('imdb_id') || changed.includes('tmdb_id') || !typed || !known.tmdb_id) return save()
    const imdb = /^\d+$/.test(typed) ? `tt${typed.padStart(7, '0')}` : typed
    if (!/tt\d{6,}/i.test(imdb)) {
      error = `Not an IMDb ID: ${typed}`
      return
    }
    busy = true
    try {
      const [found] = (await api.search(release.profile, release.request.path, imdb)).results
      if (found && found.tmdb_id !== known.tmdb_id) other = found
      else save()
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }
</script>

<form
  class="space-y-3"
  aria-label="IDs"
  onsubmit={(e) => {
    e.preventDefault()
    void check()
  }}
>
  <div class="flex flex-wrap items-end gap-2">
    {#each FIELDS as { key, label, empty } (key)}
      <div class="space-y-1">
        <label for="{uid}-{key}" class="block text-sm">{label}</label>
        <Input
          id="{uid}-{key}"
          class="w-36"
          placeholder={empty}
          autocomplete="off"
          bind:value={ids[key]}
          oninput={() => (other = null)}
        />
      </div>
    {/each}
    <Button type="submit" variant="outline" disabled={busy || !changed.length}>
      {busy ? 'Checking…' : 'Use these IDs'}
    </Button>
  </div>
  <div role="status">
    {#if other}
      <div class="space-y-2 rounded-md border p-3">
        <p>
          TMDB has {ids.imdb_id.trim()} on
          <a
            class="text-primary underline"
            href={tmdbPage(other.tmdb_id, /movie/i.test(other.media_type))}
            target="_blank"
            rel="noopener noreferrer"
          >
            {named(other)}
          </a>, not on {match.tmdb_title || match.title}. Which one is this release?
        </p>
        <div class="flex flex-wrap gap-2">
          <Button size="sm" onclick={() => other && switchTo(other)}>{named(other)}</Button>
          <Button size="sm" variant="outline" onclick={save}>
            Keep {match.tmdb_title || match.title}, with this IMDb ID
          </Button>
        </div>
      </div>
    {/if}
  </div>
  {#if error}<p class="text-destructive" role="alert">{error}</p>{/if}
  <p class="text-sm text-muted-foreground">Empty one to have it looked up again.</p>
</form>
