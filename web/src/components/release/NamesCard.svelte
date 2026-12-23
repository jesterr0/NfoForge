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
  import PartCard from './PartCard.svelte'
  import PartNotes from './PartNotes.svelte'
  import PartProblem from './PartProblem.svelte'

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

  const summary = $derived(
    names.enabled === false
      ? 'The files keep their names'
      : names.names?.length === 1
        ? names.names[0]
        : renames.length
          ? `${renames.length} new names`
          : '',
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

<PartCard
  title="Names"
  states={[at.state]}
  {summary}
  warning={notes.length ? `${notes.length} to check` : ''}
  attention
>
  <PartProblem {release} part="names" />
  <PartNotes {notes} />

  {#if release.outputNames.length && at.state === 'ready'}
    <dl class="space-y-3">
      <div>
        <dt class="text-sm font-medium">
          {release.outputNames.length > 1 ? `File names (${release.outputNames.length})` : 'File name'}
        </dt>
        <dd class="max-h-40 overflow-y-auto font-mono text-sm wrap-anywhere">
          {#each release.outputNames as name, index (index)}<div>{name}</div>{/each}
        </dd>
      </div>
      {#each release.reviewed as tracker (tracker.name)}
        <div>
          <dt class="text-sm font-medium">Title on {tracker.label}</dt>
          <dd class="font-mono text-sm wrap-anywhere">{tracker.title || 'Made by the tracker'}</dd>
        </div>
      {/each}
    </dl>
  {/if}

  <label class="flex w-fit items-center gap-2">
    <input
      type="checkbox"
      class="size-4 accent-primary"
      checked={release.request.rename ?? names.enabled ?? false}
      onchange={(e) => void release.change({ rename: e.currentTarget.checked })}
    />
    <span>{names.link_folder ? 'Give it new names when it is uploaded' : 'Rename the files when it is uploaded'}</span>
  </label>

  {#if names.enabled}
    {#if renames.length}
      <div>
        <p id="names-renames" class="mb-1.5 text-sm font-medium">New names</p>
        <RenameList {renames} labelledby="names-renames" />
        {#if names.folder && !names.link_folder}
          <p class="mt-1.5 text-sm text-muted-foreground wrap-anywhere">
            They will be in <span class="font-mono text-xs">{names.folder}</span>
          </p>
        {/if}
        {#if names.link_folder}
          <p class="mt-1.5 text-sm text-muted-foreground wrap-anywhere">
            Your files stay as they are. Hard links with these names go to {names.link_folder}
          </p>
        {/if}
      </div>
    {:else}
      <p class="text-muted-foreground">The files already have these names.</p>
    {/if}

    {#if offered}
      {#if pack}
        <p class="text-sm text-muted-foreground">
          These are the whole pack's, for its folder and title. Only the source and the release group also go in each
          episode's name; the rest is set per episode below.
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
      {#if pack}<EpisodeClaims {release} />{/if}
    {/if}
  {/if}
</PartCard>
