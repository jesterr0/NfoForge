<script lang="ts" module>
  import imdb from '../../assets/sites/imdb.svg'
  import mal from '../../assets/sites/mal.svg'
  import tmdb from '../../assets/sites/tmdb.svg'
  import tvdb from '../../assets/sites/tvdb.svg'

  // each logo on the ground it is made for, the same in every theme
  const SITES = {
    TMDB: { logo: tmdb, ground: '#0d253f' },
    IMDb: { logo: imdb, ground: '#f5c518' },
    TVDB: { logo: tvdb, ground: '#1c2b33' },
    MAL: { logo: mal, ground: '#2e51a2' },
  }
  export type Site = keyof typeof SITES
</script>

<script lang="ts">
  // A title's ID on a site, with its logo: a link to its page there, or a button to add the one that is missing.
  let { site, id, url, onadd }: { site: Site; id?: string | null; url?: string; onadd?: () => void } = $props()

  const shape =
    'inline-flex items-center gap-2 rounded-md border py-1 pr-3 pl-1 text-left outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50'
</script>

{#snippet logo()}
  <span class="grid h-8 w-11 shrink-0 place-items-center rounded-sm p-1" style:background-color={SITES[site].ground}>
    <img src={SITES[site].logo} alt="" class="max-h-full max-w-full" />
  </span>
{/snippet}

{#if id}
  <a class={[shape, 'bg-card']} href={url} target="_blank" rel="noopener noreferrer">
    {@render logo()}
    <span>
      <span class="block text-xs text-muted-foreground">{site}</span>
      <span class="block font-mono leading-tight">{id}</span>
    </span>
  </a>
{:else}
  <button type="button" class={[shape, 'border-dashed border-warning']} onclick={onadd}>
    {@render logo()}
    <span>
      <span class="block text-xs text-muted-foreground">{site}</span>
      <span class="block leading-tight font-medium text-warning">Add ID</span>
    </span>
  </button>
{/if}
