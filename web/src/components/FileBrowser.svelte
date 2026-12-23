<script lang="ts">
  // The server's folders, to pick a release (file, folder or disc) from. Read-only: names, dates and sizes only.
  // With `many`, a click on a file or on any box ticks it, a mouse press slid over rows ticks or unticks them the way
  // the first one went, Shift+click does the rows from the last one clicked, and Ctrl+A or the box at the top does all
  // that the filter shows. Arrows, Home and End move over the rows (with Shift they tick), Enter opens or chooses,
  // Backspace goes up, / goes to the filter, Alt+R opens the recent and pinned folders (the server keeps them, for every
  // browser) and F5 reads the folder again. With `profile`, what it has worked on already is marked and can be hidden.
  import ArrowUpIcon from '@lucide/svelte/icons/arrow-up'
  import ChevronDownIcon from '@lucide/svelte/icons/chevron-down'
  import ChevronUpIcon from '@lucide/svelte/icons/chevron-up'
  import FileIcon from '@lucide/svelte/icons/file'
  import FolderClockIcon from '@lucide/svelte/icons/folder-clock'
  import FolderIcon from '@lucide/svelte/icons/folder'
  import HouseIcon from '@lucide/svelte/icons/house'
  import LoaderIcon from '@lucide/svelte/icons/loader-circle'
  import PinIcon from '@lucide/svelte/icons/pin'
  import PinOffIcon from '@lucide/svelte/icons/pin-off'
  import RefreshCwIcon from '@lucide/svelte/icons/refresh-cw'
  import SearchIcon from '@lucide/svelte/icons/search'
  import { onMount, tick } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import * as DropdownMenu from '$lib/components/ui/dropdown-menu'
  import { Input } from '$lib/components/ui/input'
  import { api, type BrowseEntry, type Folders, type Listing } from '$lib/api'
  import { between, filterEntries, setPicked, sortEntries, type Sort, type SortKey } from '$lib/picking'
  import { size as sizeOf } from '$lib/size'
  import { Slide } from '$lib/slide.svelte'
  import StateBadge from './StateBadge.svelte'

  let {
    start = '',
    pick = 'any',
    many = false,
    profile,
    onchoose,
    onclose,
  }: {
    start?: string
    pick?: 'any' | 'file' | 'folder'
    /** Several may be chosen, also from different folders; they come one after the other. */
    many?: boolean
    /** Whose releases are marked. */
    profile?: string
    onchoose: (paths: string[]) => void
    onclose: () => void
  } = $props()

  let dialog = $state<HTMLDialogElement>()!
  let listing = $state<Listing | null>(null)
  let typed = $state('')
  let selected = $state<string | null>(null)
  let picked = $state<string[]>([])
  let error = $state('')
  let filter = $state('')
  let list: HTMLElement
  let finder = $state<HTMLInputElement | null>(null)
  const slide = new Slide({
    shown: () => paths,
    picked: () => picked,
    set: (next) => (picked = next),
    scroller: () => list,
  })
  let asked = 0
  /** The folder on its way, once it takes long enough to notice; everything but Stop and Cancel waits for it. */
  let slow = $state<string | null>(null)

  const SORT = 'nfoforge.browser.sort'
  const FOLDER = 'nfoforge.browser.folder'
  const HIDE = 'nfoforge.browser.hide'

  function stored(key: string): string {
    try {
      return localStorage.getItem(key) ?? ''
    } catch {
      return ''
    }
  }

  function store(key: string, value: string) {
    try {
      localStorage.setItem(key, value)
    } catch {
      // no storage: it lasts as long as this does
    }
  }

  const savedSort = stored(SORT).split(' ')
  let sort = $state<Sort>({
    key: (['name', 'modified', 'size'] as const).find((key) => key === savedSort[0]) ?? 'name',
    desc: savedSort[1] === 'desc',
  })

  /** Another column starts with the newest or largest; the same one again turns round. */
  function sortBy(key: SortKey) {
    sort = { key, desc: sort.key === key ? !sort.desc : key !== 'name' }
    store(SORT, `${key} ${sort.desc ? 'desc' : 'asc'}`)
  }

  /** The state of what NfoForge has worked on already, by its path. */
  let known = $state<Record<string, string>>({})
  let hiding = $state(stored(HIDE) === '1')
  let offered = $derived(listing?.entries.filter((entry) => !hiding || !(entry.path in known)) ?? [])
  let shown = $derived(sortEntries(filterEntries(offered, filter), sort))
  let paths = $derived(shown.map((entry) => entry.path))
  let ticked = $derived(new Set(picked))
  let tickedHere = $derived(paths.filter((path) => ticked.has(path)).length)

  /** Whether it could be opened. The keyboard goes on from the row `from`, if it is given. */
  async function open(path: string, from?: string): Promise<boolean> {
    const request = ++asked
    error = ''
    const focused = document.activeElement
    const timer = setTimeout(() => (slow = path), 200)
    let next: Listing
    let marks: Promise<Record<string, string>>
    try {
      next = await api.browse(path)
      marks = profile && next.path ? api.knownReleases(profile, next.path).catch(() => ({})) : Promise.resolve({})
      // rows are not to go away once they are shown
      if (hiding) await marks
    } catch (err) {
      if (request === asked) {
        error = err instanceof Error ? err.message : String(err)
        await refocus(focused)
      }
      return false
    } finally {
      clearTimeout(timer)
      if (request === asked) slow = null
    }
    if (request !== asked) return false
    if (next.path !== listing?.path) {
      filter = ''
      selected = null
      slide.anchor = null
      known = {}
    }
    if (hiding) known = await marks
    else marks.then((found) => request === asked && (known = found))
    listing = next
    typed = next.path
    if (from === undefined) await refocus(focused)
    else {
      await tick()
      focusRow(from)
    }
    return true
  }

  /** What had the focus lost it while everything waited, and can be gone with the folder it was in. */
  async function refocus(before: Element | null) {
    slow = null
    await tick()
    if (dialog.contains(document.activeElement)) return
    if (before instanceof HTMLElement && before !== dialog && dialog.contains(before)) before.focus()
    if (!dialog.contains(document.activeElement)) focusRow()
  }

  /** Leaves a slow folder be, and stays in this one. */
  function stop() {
    asked++
    slow = null
    typed = listing?.path ?? ''
    void tick().then(() => focusRow())
  }

  /** Opened by hand: where the next one starts. */
  async function go(path: string, from?: string) {
    if ((await open(path, from)) && listing?.path) store(FOLDER, listing.path)
  }

  const up = () => listing && listing.parent !== null && go(listing.parent, listing.path)

  let folders = $state<Folders>({ recent: [], pinned: [] })
  let foldersOpen = $state(false)
  let pinned = $derived(folders.pinned.includes(listing?.path ?? ''))

  async function pin() {
    if (!listing?.path) return
    try {
      folders = await api.pinFolder(listing.path, !pinned)
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    }
  }

  function choose(paths: string[]) {
    // a pick does not wait for this, or fail with it
    if (listing?.path) api.usedFolder(listing.path).catch(() => {})
    onchoose(paths)
  }

  onMount(async () => {
    dialog.showModal()
    list.focus()
    api.folders().then(
      (found) => (folders = found),
      () => {},
    )
    const given = start.trim().replace(/^["']|["']$/g, '')
    const last = stored(FOLDER)
    if (await open(given || last)) return
    if (listing) return
    // a path that is gone: show the roots rather than nothing, and say so if it was asked for
    const why = error
    if (await open('')) error = given ? why : ''
  })

  const rows = () => [...list.querySelectorAll<HTMLElement>('[data-row]')]

  function focusRow(path?: string) {
    const all = rows()
    ;(all.find((row) => row.dataset.row === path) ?? all[0] ?? list).focus()
  }

  const press = (path: string, e: PointerEvent) => many && slide.press(path, e)

  function toggleAll() {
    picked = setPicked(picked, paths, tickedHere < paths.length)
  }

  function clickRow(entry: BrowseEntry) {
    if (!many) selected = entry.path
    else if (entry.dir) go(entry.path)
    else if (!slide.clicked(entry.path)) slide.toggle(entry.path)
  }

  function move(row: string | undefined, key: string, shift: boolean) {
    const all = rows()
    const at = all.findIndex((one) => one.dataset.row === row)
    const to = key === 'Home' ? 0 : key === 'End' ? all.length - 1 : at + (key === 'ArrowUp' ? -1 : 1)
    const next = all[Math.max(0, Math.min(to, all.length - 1))]
    if (!next) return
    next.focus()
    const path = next.dataset.row!
    if (many && shift && row !== undefined) {
      slide.anchor ??= row
      picked = setPicked(picked, between(paths, slide.anchor, path), true)
    } else {
      slide.anchor = path
      if (!many) selected = path
    }
  }

  function onkeydown(e: KeyboardEvent) {
    slide.key()
    if (slow !== null) return
    const at = e.target as HTMLElement
    if (at.closest('[role=menu]')) return
    const typing = at.matches('input:not([type=checkbox])')
    const row = at.closest<HTMLElement>('[data-row]')?.dataset.row
    const command = (e.ctrlKey || e.metaKey) && !e.altKey
    const plain = !e.ctrlKey && !e.metaKey && !e.altKey
    if (e.key === 'F5' && plain) {
      if (listing) open(listing.path)
    } else if (e.altKey && !e.ctrlKey && !e.metaKey && e.key.toLowerCase() === 'r') {
      foldersOpen = true
    } else if (at === finder) {
      if (e.key === 'Escape' && filter)
        filter = '' // and the browser stays open
      else if (e.key === 'ArrowDown' || e.key === 'Enter')
        focusRow() // Enter would send the form this can be in
      else return
    } else if (typing) return
    else if ((e.key === 'Backspace' && plain) || (e.key === 'ArrowUp' && e.altKey)) up()
    else if (e.key === '/' && plain) finder?.focus()
    else if (command && e.key.toLowerCase() === 'a' && many) {
      if (listing?.path) toggleAll()
    } else if (plain && list.contains(at) && ['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key))
      move(row, e.key, e.shiftKey)
    else if (plain && e.key === 'Enter' && row !== undefined) {
      const entry = shown.find((one) => one.path === row)
      if (entry?.dir) go(row, '')
      else if (picked.length) choose(picked)
      else if (pick !== 'folder') choose([row])
    } else if (e.key === 'Enter' && at.matches('input')) {
      // a box does not send the form either
    } else return
    e.preventDefault()
    e.stopPropagation()
  }

  const date = new Intl.DateTimeFormat(undefined, { dateStyle: 'short', timeStyle: 'short' })
  const modified = (seconds: number | null) => (seconds === null ? '' : date.format(seconds * 1000))
  const size = (bytes: number | null) => (bytes === null ? '' : sizeOf(bytes))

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

{#snippet row(entry: BrowseEntry)}
  {#if entry.dir}<FolderIcon class="size-4 shrink-0 text-primary" />{:else}<FileIcon
      class="size-4 shrink-0 text-muted-foreground"
    />{/if}
  <span class="flex-1 break-all">{entry.name}</span>
  {#if entry.path in known}<StateBadge state={known[entry.path]} />{/if}
  <span class="w-32 shrink-0 text-xs text-muted-foreground max-sm:hidden">{modified(entry.modified)}</span>
  <span class="w-16 shrink-0 text-right text-xs text-muted-foreground">{size(entry.size)}</span>
{/snippet}

{#snippet column(key: SortKey, label: string, cls: string)}
  <button
    type="button"
    class={['flex items-center gap-1 hover:text-foreground', cls, sort.key === key && 'font-medium text-foreground']}
    aria-label="Sort by {label.toLowerCase()}"
    aria-pressed={sort.key === key}
    onclick={() => sortBy(key)}
  >
    {label}
    {#if sort.key === key}
      {#if sort.desc}<ChevronDownIcon class="size-3" />{:else}<ChevronUpIcon class="size-3" />{/if}
    {/if}
  </button>
{/snippet}

<svelte:window onpointermove={slide.move} onpointerup={slide.end} onblur={slide.end} />

<dialog
  bind:this={dialog}
  class="m-auto w-[min(48rem,calc(100vw-2rem))] rounded-lg border bg-background p-0 text-foreground backdrop:bg-black/50"
  aria-labelledby="browser-title"
  {onclose}
  {onkeydown}
>
  <div class="flex h-[80vh] flex-col">
    <div class="space-y-3 border-b p-4">
      <h2 id="browser-title" class="font-semibold">
        {many ? 'Choose releases on the server' : 'Choose a path on the server'}
      </h2>
      <form
        class="flex gap-2"
        onsubmit={(e) => {
          e.preventDefault()
          e.stopPropagation() // it can be inside another form
          go(typed)
        }}
      >
        <fieldset class="contents" disabled={slow !== null}>
          <Button
            type="button"
            variant="outline"
            size="icon"
            aria-label="Up"
            title="Up"
            disabled={!listing || listing.parent === null}
            onclick={up}
          >
            <ArrowUpIcon />
          </Button>
          <Button
            type="button"
            variant="outline"
            size="icon"
            aria-label="Home folder"
            title="Home folder"
            onclick={() => listing && go(listing.home)}
          >
            <HouseIcon />
          </Button>
          <DropdownMenu.Root bind:open={foldersOpen}>
            <DropdownMenu.Trigger>
              {#snippet child({ props })}
                <Button
                  {...props}
                  type="button"
                  variant="outline"
                  size="icon"
                  aria-label="Recent and pinned folders"
                  title="Recent and pinned folders (Alt+R)"
                >
                  <FolderClockIcon />
                </Button>
              {/snippet}
            </DropdownMenu.Trigger>
            <!-- in the dialog, as nothing outside it can be seen or clicked while it is open -->
            <DropdownMenu.Content portalProps={{ to: dialog }} class="w-[min(32rem,80vw)]">
              <DropdownMenu.Item disabled={!listing?.path} onSelect={pin}>
                {#if pinned}<PinOffIcon />Unpin this folder{:else}<PinIcon />Pin this folder{/if}
              </DropdownMenu.Item>
              {#each [{ label: 'Pinned', paths: folders.pinned, icon: PinIcon }, { label: 'Recent', paths: folders.recent, icon: FolderIcon }] as group (group.label)}
                {#if group.paths.length}
                  <DropdownMenu.Separator />
                  <DropdownMenu.Group aria-label={group.label}>
                    <DropdownMenu.Label>{group.label}</DropdownMenu.Label>
                    {#each group.paths as path (path)}
                      <DropdownMenu.Item onSelect={() => go(path, '')}>
                        <group.icon />
                        <span class="min-w-0 font-mono text-xs break-all">{path}</span>
                      </DropdownMenu.Item>
                    {/each}
                  </DropdownMenu.Group>
                {/if}
              {/each}
            </DropdownMenu.Content>
          </DropdownMenu.Root>
          <Input class="font-mono" aria-label="Folder" bind:value={typed} />
          <Button type="submit" variant="outline">Go</Button>
          <Button
            type="button"
            variant="outline"
            size="icon"
            aria-label="Refresh"
            title="Refresh (F5)"
            disabled={!listing}
            onclick={() => listing && open(listing.path)}
          >
            <RefreshCwIcon />
          </Button>
        </fieldset>
      </form>
      <search class="relative block">
        <SearchIcon
          class="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
        />
        <Input
          class="pl-8"
          type="search"
          aria-label="Filter this folder"
          placeholder="Filter this folder"
          autocapitalize="none"
          autocomplete="off"
          spellcheck="false"
          disabled={slow !== null}
          bind:ref={finder}
          bind:value={filter}
        />
      </search>
      {#if Object.keys(known).length}
        <label class="flex w-fit items-center gap-2 text-sm">
          <input
            type="checkbox"
            class="size-4 accent-primary"
            disabled={slow !== null}
            bind:checked={hiding}
            onchange={() => store(HIDE, hiding ? '1' : '')}
          />
          Hide what is already in NfoForge ({Object.keys(known).length})
        </label>
      {/if}
      {#if error}<p class="text-destructive" role="alert">{error}</p>{/if}
    </div>
    <div class="relative flex min-h-0 flex-1 flex-col">
      <div class="absolute inset-x-4 top-12 z-20 flex justify-center" role="status">
        {#if slow !== null}
          <div class="flex min-w-0 items-center gap-3 rounded-md border bg-card px-4 py-2 shadow-md">
            <LoaderIcon class="size-4 shrink-0 animate-spin text-info" />
            <span class="min-w-0 wrap-anywhere">Loading {slow || 'the drives'}…</span>
            {#if listing}<Button type="button" size="sm" variant="outline" onclick={stop}>Stop</Button>{/if}
          </div>
        {/if}
      </div>
      <div
        class={[
          'min-h-0 flex-1 overflow-y-auto px-2 pb-2 transition-opacity focus-visible:-outline-offset-2',
          slow !== null && 'opacity-40',
        ]}
        inert={slow !== null}
        aria-busy={slow !== null}
        role="group"
        aria-label="Folder contents"
        tabindex="-1"
        bind:this={list}
      >
        {#if shown.length > 1 && listing?.path}
          <div
            class="sticky top-0 z-10 flex items-center border-b bg-background py-1.5 text-xs text-muted-foreground select-none"
          >
            {#if many}
              <input
                type="checkbox"
                class="mx-2 size-4 shrink-0 accent-primary"
                aria-label="Pick all shown"
                title="All {shown.length} shown (Ctrl+A)"
                checked={tickedHere === shown.length}
                indeterminate={tickedHere > 0 && tickedHere < shown.length}
                onchange={toggleAll}
              />
            {/if}
            <div class="flex flex-1 items-center gap-3 px-3">
              {@render column('name', 'Name', 'flex-1')}
              {@render column('modified', 'Modified', 'w-32 max-sm:hidden')}
              {@render column('size', 'Size', 'w-16 justify-end')}
            </div>
          </div>
        {/if}
        <ul class="pt-1">
          {#each shown as entry (entry.path)}
            <!-- The box and the button are the keyboard's; the row only makes them a bigger target for the mouse. -->
            <li
              class="flex scroll-mt-9 items-stretch rounded-md select-none hover:bg-accent"
              data-slide={entry.path}
              onpointerenter={() => slide.over(entry.path)}
              onpointerdown={entry.dir ? undefined : (e) => press(entry.path, e)}
            >
              {#if many}
                <label
                  class="flex shrink-0 cursor-pointer items-center px-2"
                  onpointerdown={entry.dir ? (e) => press(entry.path, e) : undefined}
                >
                  <input
                    type="checkbox"
                    class="size-4 scroll-mt-9 accent-primary"
                    aria-label="Pick {entry.name}"
                    data-row={entry.path}
                    checked={ticked.has(entry.path)}
                    onclick={(e) => slide.clicked(entry.path) && e.preventDefault()}
                    onchange={() => slide.toggle(entry.path)}
                  />
                </label>
              {/if}
              <button
                type="button"
                class={[
                  'flex min-w-0 flex-1 scroll-mt-9 items-center gap-3 rounded-md px-3 py-1.5 text-left',
                  !many && selected === entry.path && 'bg-accent font-medium',
                ]}
                data-row={many ? undefined : entry.path}
                tabindex={many && !entry.dir ? -1 : undefined}
                onclick={() => clickRow(entry)}
                ondblclick={() => {
                  if (many) return
                  if (entry.dir) go(entry.path)
                  else if (pick !== 'folder') choose([entry.path])
                }}
              >
                {@render row(entry)}
              </button>
            </li>
          {:else}
            <li class="px-3 py-2 text-muted-foreground">
              {#if !listing}{slow === null
                  ? 'Loading…'
                  : ''}{:else if listing.entries.length && !offered.length}Everything here is already in NfoForge.{:else if listing.entries.length}Nothing
                here matches “{filter.trim()}”.{:else}Empty folder.{/if}
            </li>
          {/each}
        </ul>
      </div>
    </div>
    <div class="flex items-center justify-between gap-3 border-t p-4">
      <div class="min-w-0 text-xs text-muted-foreground">
        {#if picked.length}
          <p class="flex items-center gap-2" role="status">
            {picked.length} picked
            <Button type="button" variant="ghost" size="sm" disabled={slow !== null} onclick={() => (picked = [])}>
              Clear
            </Button>
          </p>
        {:else}
          <p class="truncate font-mono">{chosen ?? ''}</p>
          {#if many}<p class="max-sm:hidden">Slide over rows or Shift+click to pick several.</p>{/if}
        {/if}
      </div>
      <div class="flex shrink-0 gap-2">
        <Button type="button" variant="outline" onclick={() => dialog.close()}>Cancel</Button>
        <Button
          type="button"
          disabled={slow !== null || (!chosen && !picked.length)}
          onclick={() => choose(picked.length ? picked : [chosen!])}
        >
          {picked.length ? `Choose ${picked.length}` : 'Choose'}
        </Button>
      </div>
    </div>
  </div>
</dialog>
