<script lang="ts">
  // The new file name, and the choices it is built from. Each says where it came from; one set by hand can go back.
  import UndoIcon from '@lucide/svelte/icons/undo-2'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import type { RenameChoices } from '$lib/api'
  import { selectClass } from '$lib/form'
  import type { Release } from '$lib/release.svelte'
  import RenameList from '../RenameList.svelte'
  import EpisodeClaims from './EpisodeClaims.svelte'
  import Fold from './Fold.svelte'
  import OwnTokens from './OwnTokens.svelte'
  import PartNotes from './PartNotes.svelte'

  type Key = keyof RenameChoices

  let { release }: { release: Release } = $props()

  const at = $derived(release.parts.names)
  const names = $derived(at.details)
  const offered = $derived(release.options?.choices)
  const disc = $derived(Boolean(release.parts.input.details.disc))
  const quality = $derived(offered?.quality.find((q) => q.value === release.choice('quality')))
  const reRelease = $derived(String(release.choice('re_release') ?? ''))
  const renames = $derived(names.renames ?? [])
  const notes = $derived(names.notes ?? [])
  // a lone episode is the release, so there is only one set of values
  const pack = $derived((names.episodes?.length ?? 0) > 1)

  // what is shown until then is from before
  const done = $derived(at.state === 'ready')
  // also when no name could be made, which one of these may be the reason for
  const editable = $derived(names.enabled ?? (release.needsYou.includes('names') && release.request.rename !== false))
  const kept = $derived(
    renames.length
      ? (names.names ?? []).filter(
          (name) => !renames.some(({ to }) => to === name || to.replace(/\.[^.]+$/, '') === name),
        )
      : release.outputNames,
  )

  /** What the names are made of, in a line. */
  const made = $derived.by(() => {
    const value = (key: Key) => String(release.choice(key) ?? '')
    return [
      quality?.label,
      ...(['edition', 're_release', 'streaming_service', 'frame_size', 'localization'] as const).map(value),
      release.choice('remux') && 'REMUX',
      release.choice('hybrid') && 'HYBRID',
      value('region'),
      value('distributor'),
      value('release_group') || 'no group',
    ]
      .filter(Boolean)
      .join(' · ')
  })
  const claimed = $derived(
    Object.values(release.request.episode_claims).filter((own) => Object.keys(own).length).length,
  )

  const isSet = (key: Key) => key in release.request.rename_choices
  function origin(key: Key): string {
    if (isSet(key)) return 'set by you'
    const found = names.detected?.[key]
    if (found === undefined || found === '' || found === false) return ''
    if (names.from_profile?.includes(key)) return 'from the profile'
    return disc ? 'from the disc' : pack ? 'from every file name' : 'from the file name'
  }
  const set = (key: Key, value: string | boolean) => release.choose({ [key]: value })

  // picked from a list, or typed over it where that makes sense
  const LISTS: { key: 'edition' | 'repack_reason' | 'proper_reason'; label: string }[] = [
    { key: 'edition', label: 'Edition' },
    { key: 'repack_reason', label: 'Repack reason' },
    { key: 'proper_reason', label: 'Proper reason' },
  ]
  const lists = $derived(
    LISTS.filter(
      ({ key }) =>
        key === 'edition' || reRelease.toLowerCase().startsWith(key === 'repack_reason' ? 'repack' : 'proper'),
    ),
  )
  const SELECTS: { key: 'frame_size' | 'localization' | 're_release' | 'streaming_service'; label: string }[] = [
    { key: 're_release', label: 'Repack or proper' },
    { key: 'streaming_service', label: 'Streaming service' },
    { key: 'frame_size', label: 'Frame size' },
    { key: 'localization', label: 'Localization' },
  ]
</script>

{#snippet from(key: Key, id: string)}
  {const text = $derived(origin(key))}
  <span class="flex h-6 items-center gap-1 text-xs text-muted-foreground">
    <span {id}>{text}</span>
    {#if isSet(key)}
      <Button
        variant="ghost"
        size="icon-xs"
        title="Back to what was found"
        aria-label="Back to what was found"
        onclick={() => release.unchoose(key)}
      >
        <UndoIcon />
      </Button>
    {/if}
  </span>
{/snippet}

<div class="space-y-3 p-4" role="group" aria-labelledby="names-title">
  <h4 id="names-title" class="font-medium">
    Names
    <span class="ml-1 font-normal text-muted-foreground">
      {names.enabled === false
        ? 'The files keep theirs'
        : renames.length
          ? `${renames.length} new`
          : names.enabled
            ? 'The files already have these'
            : ''}
    </span>
  </h4>
  <PartNotes {notes} />
  {#if names.enabled !== undefined}
    <div class={{ dimmed: !done }}>
      <RenameList {renames} {kept} labelledby="names-title" />
      {#if names.link_folder}
        <p class="mt-1.5 text-sm text-muted-foreground wrap-anywhere">
          Your files stay as they are. Hard links with these names go to {names.link_folder}
        </p>
      {:else if renames.length && names.folder}
        <p class="mt-1.5 text-sm text-muted-foreground wrap-anywhere">
          {(names.names?.length ?? renames.length) > 1 ? 'They will be in' : 'It will be in'}
          <span class="font-mono text-xs">{names.folder}</span>
        </p>
      {/if}
    </div>
  {/if}
  <label class="flex w-fit items-center gap-2">
    <input
      type="checkbox"
      class="size-4 accent-primary"
      checked={release.request.rename ?? names.enabled ?? false}
      indeterminate={(release.request.rename ?? names.enabled) === undefined}
      onchange={(e) => void release.change({ rename: e.currentTarget.checked })}
    />
    <span>{names.link_folder ? 'Give it new names when it is uploaded' : 'Rename the files when it is uploaded'}</span>
  </label>
</div>

{#if editable && offered}
  <Fold
    title="Change the names"
    summary={made}
    given={Object.keys(release.request.rename_choices).length > 0}
    attention={names.enabled === undefined}
  >
    {#if pack}
      <p class="text-sm text-muted-foreground">
        These are the whole pack's, for its folder and title. The source, the release group and a change to what every
        file name has also go in each episode's name; the rest is set under Each episode.
      </p>
    {/if}
    <div class="grid gap-x-4 gap-y-2 sm:grid-cols-2 lg:grid-cols-3">
      <div>
        <label for="names-quality" class="mb-1 block text-sm font-medium">Source</label>
        <select
          id="names-quality"
          class={selectClass}
          aria-describedby="from-quality"
          value={release.choice('quality') ?? ''}
          onchange={(e) => set('quality', e.currentTarget.value)}
        >
          {#if !release.choice('quality')}<option value="">Not known</option>{/if}
          {#each offered.quality as item (item.value)}<option value={item.value}>{item.label}</option>{/each}
        </select>
        {@render from('quality', 'from-quality')}
      </div>
      <div>
        <label for="names-group" class="mb-1 block text-sm font-medium">Release group</label>
        <Input
          id="names-group"
          aria-describedby="from-release_group"
          placeholder="none"
          value={String(release.choice('release_group') ?? '')}
          onchange={(e) => set('release_group', e.currentTarget.value.trim())}
        />
        {@render from('release_group', 'from-release_group')}
      </div>
      {#each lists as { key, label } (key)}
        <div>
          <label for="names-{key}" class="mb-1 block text-sm font-medium">{label}</label>
          <Input
            id="names-{key}"
            list="names-{key}-list"
            aria-describedby="from-{key}"
            placeholder="none"
            value={String(release.choice(key) ?? '')}
            onchange={(e) => set(key, e.currentTarget.value.trim())}
          />
          <datalist id="names-{key}-list">
            {#each offered[key] as item (item)}<option value={item}></option>{/each}
          </datalist>
          {@render from(key, `from-${key}`)}
        </div>
      {/each}
      {#each SELECTS as { key, label } (key)}
        {const current = $derived(String(release.choice(key) ?? ''))}
        {const web = $derived(key !== 'streaming_service' || Boolean(quality?.web))}
        {#if !disc || key === 're_release'}
          <div>
            <label for="names-{key}" class="mb-1 block text-sm font-medium">{label}</label>
            <select
              id="names-{key}"
              class={[selectClass, 'disabled:opacity-60']}
              aria-describedby="from-{key}"
              disabled={!web}
              value={web ? current : ''}
              onchange={(e) => set(key, e.currentTarget.value)}
            >
              <option value="">{web ? 'None' : 'Only for a web source'}</option>
              {#if current && !offered[key].includes(current)}<option value={current}>{current}</option>{/if}
              {#each offered[key] as item (item)}<option value={item}>{item}</option>{/each}
            </select>
            {@render from(key, `from-${key}`)}
          </div>
        {/if}
      {/each}
      {#if disc}
        {#each [{ key: 'region', label: 'Region' }, { key: 'distributor', label: 'Distributor' }] as const as { key, label } (key)}
          <div>
            <label for="names-{key}" class="mb-1 block text-sm font-medium">{label}</label>
            <Input
              id="names-{key}"
              aria-describedby="from-{key}"
              value={String(release.choice(key) ?? '')}
              onchange={(e) => set(key, e.currentTarget.value.trim())}
            />
            {@render from(key, `from-${key}`)}
          </div>
        {/each}
      {/if}
    </div>
    {#if !disc}
      <div class="flex flex-wrap gap-x-6 gap-y-1">
        {#each [{ key: 'remux', label: 'REMUX', can: Boolean(quality?.disc) }, { key: 'hybrid', label: 'HYBRID', can: true }] as const as { key, label, can } (key)}
          <div class="flex items-center gap-2">
            <label class="flex items-center gap-2">
              <input
                type="checkbox"
                class="size-4 accent-primary"
                aria-describedby="from-{key}"
                disabled={!can}
                checked={can && Boolean(release.choice(key))}
                onchange={(e) => set(key, e.currentTarget.checked)}
              />
              <span class={{ 'text-muted-foreground': !can }}>{label}{can ? '' : ' (only from a disc)'}</span>
            </label>
            {@render from(key, `from-${key}`)}
          </div>
        {/each}
      </div>
    {/if}
  </Fold>
  {#if pack}
    <Fold
      title="Each episode"
      summary={claimed ? `${claimed} changed by you` : 'As the names above'}
      given={claimed > 0}
      dim={!done}
    >
      <EpisodeClaims {release} />
    </Fold>
  {/if}
{/if}
<OwnTokens {release} renamed={names.enabled !== false} />
