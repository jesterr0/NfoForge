<script lang="ts">
  // The server's folders, to pick a release (file, folder or disc) from. Read-only: names and sizes only.
  import ArrowUpIcon from '@lucide/svelte/icons/arrow-up'
  import FileIcon from '@lucide/svelte/icons/file'
  import FolderIcon from '@lucide/svelte/icons/folder'
  import HouseIcon from '@lucide/svelte/icons/house'
  import { onMount } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type Listing } from '$lib/api'

  let {
    start = '',
    pick = 'any',
    many = false,
    onchoose,
    onclose,
  }: {
    start?: string
    pick?: 'any' | 'file' | 'folder'
    /** Several may be chosen, also from different folders; they come one after the other. */
    many?: boolean
    onchoose: (paths: string[]) => void
    onclose: () => void
  } = $props()

  let dialog: HTMLDialogElement
  let listing = $state<Listing | null>(null)
  let typed = $state('')
  let selected = $state<string | null>(null)
  let picked = $state<string[]>([])
  let error = $state('')

  async function open(path: string) {
    error = ''
    try {
      listing = await api.browse(path)
      typed = listing.path
      selected = null
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
      // a typed path that is gone: show the roots rather than nothing
      if (!listing) listing = await api.browse('').catch(() => null)
    }
  }

  onMount(() => {
    dialog.showModal()
    open(start.trim().replace(/^["']|["']$/g, ''))
  })

  const size = (bytes: number | null) => {
    if (bytes === null) return ''
    const units = ['B', 'KB', 'MB', 'GB', 'TB']
    let value = bytes
    let unit = 0
    while (value >= 1024 && unit < units.length - 1) {
      value /= 1024
      unit++
    }
    return `${value.toFixed(unit ? 1 : 0)} ${units[unit]}`
  }

  // what "Choose" takes: the picked entry, or the open folder itself
  let chosen = $derived.by(() => {
    if (!listing) return null
    const entry = listing.entries.find((item) => item.path === selected)
    if (entry) {
      if (pick === 'file' && entry.dir) return null
      if (pick === 'folder' && !entry.dir) return null
      return entry.path
    }
    return pick !== 'file' && listing.path ? listing.path : null
  })
</script>

{#snippet row(entry: Listing['entries'][number])}
  {#if entry.dir}<FolderIcon class="size-4 shrink-0 text-primary" />{:else}<FileIcon
      class="size-4 shrink-0 text-muted-foreground"
    />{/if}
  <span class="flex-1 break-all">{entry.name}</span>
  <span class="shrink-0 text-xs text-muted-foreground">{size(entry.size)}</span>
{/snippet}

<dialog
  bind:this={dialog}
  class="m-auto w-[min(48rem,calc(100vw-2rem))] rounded-lg border bg-background p-0 text-foreground backdrop:bg-black/50"
  aria-labelledby="browser-title"
  {onclose}
>
  <div class="flex max-h-[80vh] flex-col">
    <div class="space-y-3 border-b p-4">
      <h2 id="browser-title" class="font-semibold">
        {many ? 'Choose releases on the server' : 'Choose a path on the server'}
      </h2>
      <form
        class="flex gap-2"
        onsubmit={(e) => {
          e.preventDefault()
          open(typed)
        }}
      >
        <Button
          type="button"
          variant="outline"
          size="icon"
          aria-label="Up"
          title="Up"
          disabled={!listing || listing.parent === null}
          onclick={() => listing && open(listing.parent ?? '')}
        >
          <ArrowUpIcon />
        </Button>
        <Button
          type="button"
          variant="outline"
          size="icon"
          aria-label="Home folder"
          title="Home folder"
          onclick={() => listing && open(listing.home)}
        >
          <HouseIcon />
        </Button>
        <Input class="font-mono" aria-label="Folder" bind:value={typed} />
        <Button type="submit" variant="outline">Go</Button>
      </form>
      {#if error}<p class="text-destructive" role="alert">{error}</p>{/if}
    </div>
    <ul class="min-h-48 flex-1 overflow-y-auto p-2" aria-label="Folder contents">
      {#if listing}
        {#each listing.entries as entry (entry.path)}
          <li class="flex items-center">
            {#if many}
              <input
                type="checkbox"
                class="ml-2 size-4 shrink-0 accent-primary"
                aria-label="Pick {entry.name}"
                value={entry.path}
                bind:group={picked}
              />
            {/if}
            <button
              type="button"
              class={[
                'flex w-full items-center gap-3 rounded-md px-3 py-1.5 text-left hover:bg-accent',
                selected === entry.path && 'bg-accent font-medium',
              ]}
              onclick={() => (selected = entry.path)}
              ondblclick={() => (entry.dir ? open(entry.path) : pick !== 'folder' && !many && onchoose([entry.path]))}
            >
              {@render row(entry)}
            </button>
          </li>
        {:else}
          <li class="px-3 py-2 text-muted-foreground">Empty folder.</li>
        {/each}
      {:else}
        <li class="px-3 py-2 text-muted-foreground" role="status">Loading…</li>
      {/if}
    </ul>
    <div class="flex items-center justify-between gap-3 border-t p-4">
      <p class="truncate font-mono text-xs text-muted-foreground">
        {picked.length ? `${picked.length} picked` : (chosen ?? '')}
      </p>
      <div class="flex shrink-0 gap-2">
        <Button type="button" variant="outline" onclick={() => dialog.close()}>Cancel</Button>
        <Button
          type="button"
          disabled={!chosen && !picked.length}
          onclick={() => onchoose(picked.length ? picked : [chosen!])}
        >
          {picked.length ? `Choose ${picked.length}` : 'Choose'}
        </Button>
      </div>
    </div>
  </div>
</dialog>
