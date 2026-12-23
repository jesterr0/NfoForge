<script lang="ts">
  // What each episode of a pack has of its own: a pack put together from several sources can hold one REPACK.
  import UndoIcon from '@lucide/svelte/icons/undo-2'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import type { EpisodeClaim } from '$lib/api'
  import { selectClass } from '$lib/form'
  import type { Release } from '$lib/release.svelte'

  let { release }: { release: Release } = $props()

  const uid = $props.id()
  /** With more files than this there is a box to find one. */
  const MANY = 12

  const rows = $derived(release.parts.names.details.episodes ?? [])
  const offered = $derived(release.options!.choices)
  const quality = $derived(offered.quality.find((q) => q.value === release.choice('quality')))

  // REMUX needs a disc and a service needs web, as for the whole pack
  const CLAIMS: { key: EpisodeClaim; label: string }[] = $derived([
    { key: 'edition', label: 'Edition' },
    { key: 're_release', label: 'Repack or proper' },
    ...(!quality || quality.web ? [{ key: 'streaming_service' as const, label: 'Streaming service' }] : []),
    { key: 'frame_size', label: 'Frame size' },
    { key: 'localization', label: 'Localization' },
    ...(!quality || quality.disc ? [{ key: 'remux' as const, label: 'REMUX' }] : []),
    { key: 'hybrid', label: 'HYBRID' },
  ])
  const values = (key: EpisodeClaim): string[] =>
    key === 'remux' ? ['REMUX'] : key === 'hybrid' ? ['HYBRID'] : offered[key]

  let search = $state('')
  const shown = $derived(rows.filter((row) => row.file.toLowerCase().includes(search.trim().toLowerCase())))
  let editing = $state<string | null>(null)

  let every = $state<EpisodeClaim>('edition')
  let everyValue = $state('')
  const files = $derived(rows.map((row) => row.file))
  const isSet = (file: string, key: EpisodeClaim) => key in (release.request.episode_claims[file] ?? {})
  const everySet = $derived(files.some((file) => isSet(file, every)))
</script>

{#snippet picker(id: string, key: EpisodeClaim, value: string, set: (value: string) => void)}
  {#if key === 'edition'}
    <Input {id} list="{uid}-editions" placeholder="none" {value} onchange={(e) => set(e.currentTarget.value.trim())} />
  {:else}
    <select {id} class={selectClass} {value} onchange={(e) => set(e.currentTarget.value)}>
      <option value="">None</option>
      {#each values(key) as item (item)}<option value={item}>{item}</option>{/each}
    </select>
  {/if}
{/snippet}

<datalist id="{uid}-editions">
  {#each offered.edition as item (item)}<option value={item}></option>{/each}
</datalist>

<div class="space-y-3">
  <p class="text-sm text-muted-foreground">
    Read from each file's own name, unless changed for the whole pack above. Change one, or all of them at once.
  </p>

  <div class="flex flex-wrap items-end gap-2">
    <div class="w-44">
      <label for="{uid}-every" class="mb-1 block text-sm">Every episode's</label>
      <select id="{uid}-every" class={selectClass} bind:value={every} onchange={() => (everyValue = '')}>
        {#each CLAIMS as { key, label } (key)}<option value={key}>{label}</option>{/each}
      </select>
    </div>
    <div class="w-52">
      <label for="{uid}-value" class="mb-1 block text-sm">is</label>
      {@render picker(`${uid}-value`, every, everyValue, (value) => (everyValue = value))}
    </div>
    <Button variant="outline" onclick={() => release.claim(files, every, everyValue)}>Set for all</Button>
    {#if everySet}
      <Button variant="ghost" onclick={() => release.claim(files, every, null)}>
        <UndoIcon />Back to the file names
      </Button>
    {/if}
  </div>

  {#if rows.length > MANY}
    <Input type="search" aria-label="Find an episode's file" placeholder="Find a file" bind:value={search} />
  {/if}
  <!-- svelte-ignore a11y_no_noninteractive_tabindex (it scrolls, so it has to be reachable) -->
  <ul class="well max-h-96 overflow-y-auto rounded-md border" tabindex="0" aria-label="Each episode">
    {#each shown as row, i (row.file)}
      {const open = $derived(editing === row.file)}
      {const has = $derived(CLAIMS.flatMap(({ key }) => row.claims[key] || []))}
      {const changed = $derived(CLAIMS.some(({ key }) => isSet(row.file, key)))}
      <li class="border-b px-3 py-2 last:border-0">
        <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span class="min-w-0 flex-1 basis-60 font-mono text-xs break-all">{row.file}</span>
          <span class="text-sm">{has.join(', ')}</span>
          {#if changed}<span class="text-xs text-muted-foreground">set by you</span>{/if}
          <Button
            size="xs"
            variant="outline"
            aria-expanded={open}
            aria-label="{open ? 'Close' : 'Change'} {row.file}"
            onclick={() => (editing = open ? null : row.file)}
          >
            {open ? 'Close' : 'Change'}
          </Button>
        </div>
        {#if open}
          <div class="mt-2 grid gap-x-4 gap-y-1 sm:grid-cols-2 lg:grid-cols-3">
            {#each CLAIMS as { key, label } (key)}
              {const id = $derived(`${uid}-${i}-${key}`)}
              <div>
                <label for={id} class="mb-1 block text-sm">{label}</label>
                {@render picker(id, key, row.claims[key] ?? '', (value) => release.claim([row.file], key, value))}
                <span class="flex h-6 items-center gap-1 text-xs text-muted-foreground">
                  {#if isSet(row.file, key)}
                    set by you
                    <Button
                      variant="ghost"
                      size="icon-xs"
                      title="Back to what the file name says"
                      aria-label="{label}: back to what the file name says"
                      onclick={() => release.claim([row.file], key, null)}
                    >
                      <UndoIcon />
                    </Button>
                  {:else if (row.claims[key] ?? '') !== (row.detected[key] ?? '')}
                    set for the whole pack
                  {:else if row.detected[key]}from the file name{/if}
                </span>
              </div>
            {/each}
          </div>
        {/if}
      </li>
    {:else}
      <li class="px-3 py-2 text-muted-foreground">No file has that in its name.</li>
    {/each}
  </ul>
</div>
