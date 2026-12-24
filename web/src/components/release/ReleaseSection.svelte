<script lang="ts">
  // Whether this is the right thing: the title it was matched to, its files, and a series' episodes.
  import CircleAlertIcon from '@lucide/svelte/icons/circle-alert'
  import PencilIcon from '@lucide/svelte/icons/pencil'
  import RefreshCwIcon from '@lucide/svelte/icons/refresh-cw'
  import SearchIcon from '@lucide/svelte/icons/search'
  import { untrack } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { selectClass } from '$lib/form'
  import type { Release } from '$lib/release.svelte'
  import PairList from '../PairList.svelte'
  import ClaimsNotice from './ClaimsNotice.svelte'
  import Episodes from './Episodes.svelte'
  import Fold from './Fold.svelte'
  import IdEditor from './IdEditor.svelte'
  import Section from './Section.svelte'
  import SiteId, { type Site } from './SiteId.svelte'
  import TitleSearch from './TitleSearch.svelte'

  let { release }: { release: Release } = $props()

  const input = $derived(release.parts.input)
  const at = $derived(release.parts.match)
  const match = $derived(at.details)
  const title = $derived(match.title ? `${match.title}${match.year ? ` (${match.year})` : ''}` : '')
  const given = $derived(
    Boolean(release.request.tmdb_id || release.request.imdb_id || release.request.tvdb_id || release.request.mal_id),
  )
  const looking = $derived([input.state, at.state].some((state) => state === 'working' || state === 'stale'))
  // it is asked at the top of the page then, with the same search
  const asked = $derived(release.needsYou.includes('match'))
  const editable = $derived(!asked && !input.question)

  // only addresses made here or by TMDB, and only of the shape they should have
  const links = $derived<{ label: Site; id?: string | null; url: string }[]>([
    {
      label: 'TMDB',
      id: match.tmdb_id,
      url: `https://www.themoviedb.org/${release.series ? 'tv' : 'movie'}/${match.tmdb_id}`,
    },
    { label: 'IMDb', id: match.imdb_id, url: `https://www.imdb.com/title/${match.imdb_id}/` },
    { label: 'TVDB', id: match.tvdb_id, url: `https://www.thetvdb.com/dereferrer/series/${match.tvdb_id}` },
    { label: 'MAL', id: match.mal_id, url: `https://myanimelist.net/anime/${match.mal_id}` },
  ])
  // where to look one up by hand
  const lookup = (site: 'IMDb' | 'TVDB') =>
    site === 'IMDb'
      ? `https://www.imdb.com/find/?s=tt&q=${encodeURIComponent(match.original_title || match.title || '')}`
      : `https://www.thetvdb.com/search?query=${encodeURIComponent(match.title || '')}`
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

  // the one in the file's name, when TMDB has another: a film is often shown a year before it is released
  const fileYear = $derived(match.file_year && match.file_year !== match.tmdb_year ? match.file_year : null)

  let changing = $state(false)
  let editing = $state(false)
  let used = $state(false)
  let box = $state<HTMLElement>()

  // opened while there was no title yet: it is done once one is found, unless it is being used
  let early = false
  $effect(() => {
    if (!title || !early) return
    early = false
    if (!(untrack(() => used) || box?.contains(document.activeElement))) changing = false
  })
  function change() {
    changing = !changing
    editing = false
    early = changing && !title
  }

  const files = $derived(input.details.files ?? [])
  // with the question they are in it, and with a problem beside it
  const pairs = $derived(input.state === 'needs_input' || input.state === 'error' ? [] : (input.details.pairs ?? []))
  const held = $derived(
    [
      input.details.disc || (files.length === 1 ? files[0] : files.length ? `${files.length} files` : ''),
      pairs.length && (pairs.length === 1 ? 'beside its source' : 'each beside its source'),
    ]
      .filter(Boolean)
      .join(', '),
  )
  const playlists = $derived(input.details.playlists ?? [])
</script>

<Section id="release" title="Release" warning={release.toCheck.release ? `${release.toCheck.release} to check` : ''}>
  <ClaimsNotice {release} />

  <div class="space-y-3 p-4">
    {#if title}
      <!-- the one from before, while it is looked up again -->
      <div class={['flex gap-4', looking && 'dimmed']}>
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
          {#if match.plot}<p class="line-clamp-2 max-w-prose">{match.plot}</p>{/if}
          <div class="flex flex-wrap gap-2 pt-1">
            {#each links as { label, id, url } (label)}
              {#if id}
                <SiteId site={label} {id} {url} />
              {:else if editable && release.missingIds.some((site) => site === label)}
                <SiteId site={label} onadd={() => ((editing = true), (changing = false))} />
              {/if}
            {/each}
          </div>
        </div>
      </div>
    {:else}
      <p class="wrap-anywhere">{release.view.name}</p>
    {/if}

    {#each release.missingIds as site (site)}
      <p class="flex flex-wrap items-center gap-x-2 gap-y-1 text-warning">
        <CircleAlertIcon class="size-4 shrink-0" />
        <span>
          No {site} ID was found. You can still upload, or
          <a class="underline" href={lookup(site)} target="_blank" rel="noopener noreferrer">look for it on {site}</a>
          and add it here.
        </span>
      </p>
    {/each}

    {#if release.yearDiffers}
      <div class="flex flex-wrap items-center gap-2">
        <p class="flex items-center gap-2 text-warning">
          <CircleAlertIcon class="size-4 shrink-0" />
          The file name says {match.file_year} and TMDB says {match.tmdb_year}. If it is the right title, which year is
          used?
        </p>
        <Button variant="outline" size="sm" onclick={() => void release.change({ year: match.file_year })}>
          Use {match.file_year}
        </Button>
        <Button variant="outline" size="sm" onclick={() => void release.change({ year: match.tmdb_year })}>
          Keep {match.tmdb_year}
        </Button>
      </div>
    {/if}

    {#if editable}
      <div class="flex flex-wrap items-center gap-2">
        <Button variant="outline" size="sm" aria-expanded={changing} onclick={change}>
          <SearchIcon />{title ? 'Not this one' : 'Pick the title myself'}
        </Button>
        {#if title && at.state === 'ready'}
          <Button
            variant="outline"
            size="sm"
            aria-expanded={editing}
            onclick={() => {
              editing = !editing
              changing = false
            }}
          >
            <PencilIcon />Edit IDs
          </Button>
          <Button variant="outline" size="sm" disabled={release.saving > 0} onclick={() => void release.redo('match')}>
            <RefreshCwIcon />Refresh metadata
          </Button>
        {/if}
        {#if match.known_by && title}
          <span class="text-sm text-muted-foreground">{match.known_by} has it as this.</span>
        {/if}
        {#if given}
          <span class="text-sm text-muted-foreground">Set by you.</span>
          <Button
            variant="ghost"
            size="sm"
            onclick={() => {
              changing = editing = false
              void release.change({ tmdb_id: null, imdb_id: null, tvdb_id: null, mal_id: null })
            }}
          >
            Match it from the file name again
          </Button>
        {/if}
        {#if !title && looking}
          <span class="text-sm text-muted-foreground">
            {input.state === 'ready'
              ? 'It is being looked up on TMDB.'
              : 'It is looked up by itself once the files are read.'}
          </span>
        {/if}
      </div>
      {#if changing}
        <div bind:this={box}><TitleSearch {release} bind:used onclose={() => (changing = false)} /></div>
      {:else if editing}
        <div class="well rounded-md border p-3"><IdEditor {release} onclose={() => (editing = false)} /></div>
      {/if}
    {/if}
  </div>

  {#if titles.length || unlisted}
    <Fold
      title="Title to use"
      summary={release.request.alt_title || "TMDB's own"}
      given={Boolean(release.request.alt_title)}
    >
      <select
        class={[selectClass, 'max-w-lg']}
        aria-label="Title to use"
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
    </Fold>
  {/if}

  {#if title && match.year}
    <Fold
      title="Year to use"
      summary={fileYear && match.year !== fileYear
        ? `${match.year}, but the file name says ${fileYear}`
        : `${match.year}`}
      given={Boolean(release.request.year)}
    >
      <div class="flex flex-wrap items-center gap-2">
        <Input
          type="number"
          class="w-28"
          min="1870"
          max="2100"
          aria-label="Year to use"
          value={match.year}
          onchange={(e) => {
            if (!e.currentTarget.reportValidity()) return
            const year = e.currentTarget.valueAsNumber
            void release.change({ year: year && year !== match.tmdb_year ? year : null })
          }}
        />
        {#if fileYear && match.year !== fileYear}
          <Button variant="outline" size="sm" onclick={() => void release.change({ year: fileYear })}>
            Use {fileYear} from the file name
          </Button>
        {/if}
        {#if release.request.year && release.request.year !== match.tmdb_year}
          <Button variant="ghost" size="sm" onclick={() => void release.change({ year: null })}>
            Use TMDB's{match.tmdb_year ? `, ${match.tmdb_year}` : ''}
          </Button>
        {/if}
      </div>
    </Fold>
  {/if}

  {#if playlists.length > 1 && input.details.playlist && !input.question}
    <Fold
      title="Playlist of the disc"
      summary={playlists.find((item) => item.value === input.details.playlist)?.label}
      given={Boolean(release.request.playlist)}
    >
      <select
        class={[selectClass, 'max-w-lg']}
        aria-label="Playlist of the disc"
        value={input.details.playlist}
        onchange={(e) => void release.change({ playlist: e.currentTarget.value })}
      >
        {#each playlists as item (item.value)}<option value={item.value}>{item.label}</option>{/each}
      </select>
    </Fold>
  {/if}

  {#if files.length}
    <Fold title={pairs.length ? 'Files and sources' : 'Files'} summary={held}>
      <p class="font-mono text-xs wrap-anywhere text-muted-foreground">{input.details.path}</p>
      {#if pairs.length}
        <PairList {pairs} {release} />
      {:else}
        <!-- svelte-ignore a11y_no_noninteractive_tabindex (it scrolls, so it has to be reachable) -->
        <ul class="max-h-60 space-y-1 overflow-y-auto font-mono text-xs" aria-label="Files" tabindex="0">
          {#each files as file, i (i)}<li class="wrap-anywhere">{file}</li>{/each}
        </ul>
      {/if}
    </Fold>
  {/if}

  {#if release.series}<Episodes {release} />{/if}
</Section>
