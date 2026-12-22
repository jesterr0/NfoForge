<script lang="ts">
  // Everything about the profile and the server, a section at a time (#/settings/<section>). The profile's settings are
  // edited here: Save sends only what changed, the server refuses a change that would stop the profile loading, and
  // keeps a copy of the file before writing it. Changes not saved yet are kept while other pages are open.
  import CircleAlertIcon from '@lucide/svelte/icons/circle-alert'
  import { toast } from 'svelte-sonner'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import {
    api,
    ApiError,
    type AuthStatus,
    type Profiles,
    type SettingGroup as Group,
    type SettingsForm,
    type Tracker,
  } from '$lib/api'
  import { drafts } from '$lib/drafts.svelte'
  import { router } from '$lib/router.svelte'
  import LoginSettings from '../components/LoginSettings.svelte'
  import PluginList from '../components/PluginList.svelte'
  import ProfileCheck from '../components/ProfileCheck.svelte'
  import SettingGroup from '../components/SettingGroup.svelte'

  let { name, info, auth = $bindable() }: { name: string | null; info: Profiles | null; auth: AuthStatus } = $props()

  // the profile's sections by what they are for; one named nowhere here is shown under Other
  const AREAS: { title: string; sections: string[] }[] = [
    { title: 'Uploading', sections: ['tracker', 'torrent_client', 'watch_folder', 'image_hosts', 'screenshots'] },
    {
      title: 'Names and NFOs',
      sections: [
        'movie_management',
        'series_management',
        'disc_management',
        'global_management',
        'template_settings',
        'user_tokens',
        'release_notes',
      ],
    },
    { title: 'NfoForge', sections: ['general', 'api_keys', 'dependencies', 'plugins', 'desktop'] },
  ]

  let form = $state<SettingsForm | null>(null)
  let trackers = $state<Tracker[]>([])
  let loadError = $state('')
  let filter = $state('')
  let busy = $state(false)
  let error = $state('')
  let conflict = $state(false)

  // the inputs write into this object, so it has to be there before they do
  // svelte-ignore state_referenced_locally (the page is made anew for another profile)
  if (name) drafts.open(name)
  const edits = $derived(name ? drafts.for(name) : {})
  const changed = $derived(Object.keys(edits).length)
  const needle = $derived(filter.trim().toLowerCase())

  type Entry = { id: string; title: string }
  const areas = $derived.by(() => {
    const sections = form?.sections ?? []
    const placed = AREAS.map((area) => ({
      title: area.title,
      entries: area.sections.flatMap((id): Entry[] => {
        const found = sections.find((s) => s.path === id)
        return found ? [{ id, title: found.title }] : []
      }),
    }))
    const known = new Set(AREAS.flatMap((area) => area.sections))
    const other = sections.filter((s) => !known.has(s.path)).map((s) => ({ id: s.path, title: s.title }))
    return [
      ...(name ? [{ title: 'Profile', entries: [{ id: 'check', title: 'Check' }] }] : []),
      ...placed,
      { title: 'Other', entries: other },
      { title: 'Server', entries: [{ id: 'access', title: 'Login' }] },
    ].filter((area) => area.entries.length)
  })
  const entries = $derived(areas.flatMap((area) => area.entries))
  const section = $derived(router.id ?? (name ? 'check' : 'access'))
  const open = $derived(form?.sections.find((s) => s.path === section))

  const match = (label: string, path: string) =>
    !needle || label.toLowerCase().includes(needle) || path.toLowerCase().includes(needle)
  // a table whose own name matches (a tracker's) is shown whole
  const pruned = (g: Group): Group | null => {
    if (g.title.toLowerCase().includes(needle)) return g
    const fields = g.fields.filter((f) => match(f.label, f.path))
    const groups = g.groups.flatMap((child) => pruned(child) ?? [])
    return fields.length || groups.length ? { ...g, fields, groups } : null
  }
  const results = $derived(needle && form ? form.sections.flatMap((s) => pruned(s) ?? []) : [])
  const countEdits = (g: Group | undefined): number =>
    g ? g.fields.filter((f) => f.path in edits).length + g.groups.reduce((n, child) => n + countEdits(child), 0) : 0

  async function loadTrackers() {
    // only for the marks beside each tracker: a profile that does not load has none
    trackers = name ? await api.trackers(name).catch(() => []) : []
  }

  async function load() {
    if (!name) return
    loadError = ''
    try {
      form = await api.settings(name)
      conflict = false
      error = ''
      void loadTrackers()
    } catch (err) {
      loadError = err instanceof Error ? err.message : String(err)
    }
  }

  $effect(() => {
    void load()
  })

  async function save() {
    if (!form || !name || !changed || busy) return
    busy = true
    error = ''
    try {
      const result = await api.saveSettings(name, form.version, $state.snapshot(edits))
      form = result
      drafts.set(name, {})
      const count = result.changed.length
      toast.success(count ? `Saved ${count} setting${count === 1 ? '' : 's'}` : 'Nothing had changed', {
        description: result.backup ? `The previous file is kept at ${result.backup}` : undefined,
      })
      void loadTrackers()
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
      conflict = err instanceof ApiError && err.status === 409
    } finally {
      busy = false
    }
  }

  function discard() {
    if (name) drafts.set(name, {})
    error = ''
  }

  function onkeydown(e: KeyboardEvent) {
    if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === 's') {
      e.preventDefault()
      void save()
    }
  }

  function goTo(id: string) {
    filter = ''
    router.go('settings', id)
  }

  const credentials: Record<string, string> = { set: 'ready', none: 'not set up' }
</script>

<svelte:window {onkeydown} />

{#snippet trackerState(group: Group)}
  {const tracker = $derived(trackers.find((t) => t.name === group.title))}
  {#if tracker}
    <span class="ml-2 font-mono text-xs font-normal text-muted-foreground">{tracker.code}</span>
    <span
      class={[
        'ml-2 text-xs font-normal',
        tracker.credentials === 'set'
          ? 'text-success'
          : tracker.credentials === 'none'
            ? 'text-muted-foreground'
            : 'text-warning',
      ]}
    >
      {credentials[tracker.credentials] ?? `${tracker.credentials} credentials`}
    </span>
    {#if !tracker.uploads}<span class="ml-2 text-xs font-normal text-warning">uploads off</span>{/if}
  {/if}
{/snippet}

{#snippet fields(group: Group)}
  {#if name}
    <SettingGroup
      {group}
      bind:edits={() => drafts.for(name), (next) => drafts.set(name, next)}
      filtering={Boolean(needle)}
      summary={group.path === 'tracker' ? trackerState : undefined}
    />
  {/if}
{/snippet}

<div class="grid gap-x-8 gap-y-4 md:grid-cols-[12rem_minmax(0,1fr)]">
  <div
    class="md:sticky md:top-0 md:max-h-dvh md:self-start md:overflow-y-auto md:p-1 md:pb-6 md:[scrollbar-width:thin]"
  >
    {#if form}
      <Input data-find type="search" aria-label="Find a setting" placeholder="Find a setting" bind:value={filter} />
    {/if}
    <select
      class="mt-2 w-full rounded-md border bg-background px-2 py-1.5 md:hidden"
      aria-label="Section"
      value={section}
      onchange={(e) => goTo(e.currentTarget.value)}
    >
      {#each areas as area (area.title)}
        <optgroup label={area.title}>
          {#each area.entries as entry (entry.id)}<option value={entry.id}>{entry.title}</option>{/each}
        </optgroup>
      {/each}
    </select>
    <nav class="mt-3 hidden space-y-4 md:block" aria-label="Settings sections">
      {#each areas as area (area.title)}
        <div>
          <h2 class="mb-1 px-2 text-xs font-medium text-muted-foreground">{area.title}</h2>
          <ul>
            {#each area.entries as entry (entry.id)}
              {const current = $derived(!needle && section === entry.id)}
              {const count = $derived(countEdits(form?.sections.find((s) => s.path === entry.id)))}
              <li>
                <a
                  href={router.href('settings', entry.id)}
                  class={[
                    'flex items-center rounded-md px-2 py-1 hover:bg-accent',
                    current && 'bg-primary/15 font-semibold',
                  ]}
                  aria-current={current ? 'page' : undefined}
                  onclick={() => (filter = '')}
                >
                  {entry.title}
                  {#if count}
                    <span class="ml-auto text-xs text-primary tabular-nums" title="Unsaved changes">
                      {count}<span class="sr-only"> unsaved</span>
                    </span>
                  {/if}
                </a>
              </li>
            {/each}
          </ul>
        </div>
      {/each}
    </nav>
  </div>

  <div class="min-w-0 space-y-4">
    {#if loadError && section !== 'access'}
      <p class="rounded-md border border-destructive/40 bg-destructive/5 p-3 text-destructive" role="alert">
        {loadError}
      </p>
    {/if}
    {#if form?.problem}
      <p class="flex gap-2 rounded-md border border-destructive/40 bg-destructive/5 p-3 text-destructive" role="alert">
        <CircleAlertIcon class="mt-0.5 size-4 shrink-0" />
        <span>This profile does not load as it is: {form.problem}</span>
      </p>
    {/if}

    {#if needle}
      {#each results as s (s.path)}
        <section class="space-y-4" aria-label={s.title}>
          <h2 class="text-base font-semibold">{s.title}</h2>
          {@render fields(s)}
        </section>
      {:else}
        <p class="text-muted-foreground">No setting matches “{filter}”.</p>
      {/each}
    {:else if section === 'access'}
      <LoginSettings bind:status={auth} />
    {:else if section === 'check' && name && info}
      <ProfileCheck {name} {info} />
    {:else if open}
      <section class="space-y-4" aria-label={open.title}>
        <h2 class="text-base font-semibold">{open.title}</h2>
        {#if section === 'desktop'}
          <p class="text-muted-foreground">Only the desktop app uses these.</p>
        {/if}
        {@render fields(open)}
      </section>
      {#if section === 'plugins' && name}
        <!-- read again once a save may have turned plugins on -->
        {#key form?.version}<PluginList {name} />{/key}
      {/if}
    {:else if form && !entries.some((entry) => entry.id === section)}
      <p class="text-muted-foreground">There is no such section.</p>
    {:else if !form && !loadError && name}
      <p class="text-muted-foreground" role="status">Loading…</p>
    {/if}

    {#if changed || error}
      <div class="sticky bottom-0 -mx-2 flex flex-wrap items-center gap-3 border-t bg-background px-2 py-3">
        <Button onclick={save} disabled={busy || !changed || !form}>
          {busy ? 'Saving…' : `Save ${changed} change${changed === 1 ? '' : 's'}`}
        </Button>
        <Button variant="ghost" onclick={discard} disabled={busy}>Discard</Button>
        {#if conflict}<Button variant="secondary" onclick={load}>Reload, keeping my changes</Button>{/if}
        {#if error}
          <p class="text-destructive" role="alert">{error}</p>
        {:else}
          <p class="text-xs text-muted-foreground">If the desktop app has this profile open, close it first.</p>
        {/if}
      </div>
    {/if}
  </div>
</div>
