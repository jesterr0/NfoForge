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
    type Site,
    type Tracker,
    type UserToken,
  } from '$lib/api'
  import { appearance } from '$lib/appearance.svelte'
  import { drafts } from '$lib/drafts.svelte'
  import { layout } from '$lib/layout.svelte'
  import { fieldsOf, valueOf } from '$lib/form'
  import { router } from '$lib/router.svelte'
  import AboutSettings from '../components/AboutSettings.svelte'
  import ApiKeySettings from '../components/ApiKeySettings.svelte'
  import AppearanceSettings from '../components/AppearanceSettings.svelte'
  import BackupSettings from '../components/BackupSettings.svelte'
  import ClientTest from '../components/ClientTest.svelte'
  import LibrariesInput from '../components/LibrariesInput.svelte'
  import LoginSettings from '../components/LoginSettings.svelte'
  import LogSettings from '../components/LogSettings.svelte'
  import PluginList from '../components/PluginList.svelte'
  import ProfileCheck from '../components/ProfileCheck.svelte'
  import ProfileList from '../components/ProfileList.svelte'
  import SendFolderTest from '../components/SendFolderTest.svelte'
  import SettingGroup from '../components/SettingGroup.svelte'
  import SettingsCard from '../components/SettingsCard.svelte'
  import StorageSettings from '../components/StorageSettings.svelte'
  import UserTokensInput from '../components/UserTokensInput.svelte'
  import WebhookTest from '../components/WebhookTest.svelte'
  import ImageHostSettings from '../components/settings/ImageHostSettings.svelte'
  import NameSettings from '../components/settings/NameSettings.svelte'
  import NamingRules from '../components/settings/NamingRules.svelte'
  import TemplateSettings from '../components/settings/TemplateSettings.svelte'
  import TrackerSettings from '../components/settings/TrackerSettings.svelte'

  let { name, info, auth = $bindable() }: { name: string | null; info: Profiles | null; auth: AuthStatus } = $props()

  // the profile's sections by what they are for; one named nowhere here is shown under Other
  const AREAS: { title: string; sections: string[] }[] = [
    { title: 'Uploading', sections: ['tracker', 'torrent_client', 'watch_folder', 'image_hosts', 'screenshots'] },
    {
      title: 'Names and NFOs',
      sections: ['movie_management', 'series_management', 'global_management', 'template_settings', 'user_tokens'],
    },
    { title: 'NfoForge', sections: ['general', 'libraries', 'enc0re', 'dependencies', 'plugins'] },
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
      {
        title: 'Profile',
        entries: [
          ...(name
            ? [
                { id: 'check', title: 'Check' },
                { id: 'profiles', title: 'Profiles' },
              ]
            : []),
          { id: 'appearance', title: 'Appearance' },
        ],
      },
      ...placed,
      { title: 'Other', entries: other },
      {
        title: 'Server',
        entries: [
          { id: 'access', title: 'Login' },
          { id: 'backup', title: 'Backup and storage' },
          { id: 'logs', title: 'Logs' },
          { id: 'about', title: 'About' },
        ],
      },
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
      drafts.mayStore(
        name,
        form.sections
          .flatMap(fieldsOf)
          .filter((field) => field.kind !== 'secret' && field.kind !== 'sites')
          .map((field) => field.path),
      )
      conflict = false
      error = ''
      void loadTrackers()
    } catch (err) {
      loadError = err instanceof Error ? err.message : String(err)
    }
  }

  $effect(() => {
    // a look saved meanwhile changed the file, and a save has to know its version
    void appearance.saved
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

  // what the sections with a layout of their own are given
  const edit = {
    get: () => (name ? drafts.for(name) : {}),
    set: (next: Record<string, unknown>) => {
      if (name) drafts.set(name, next)
    },
  }
  const ownTokens = $derived(
    form?.sections.find((s) => s.path === 'user_tokens')?.fields.find((f) => f.kind === 'tokens'),
  )
  const libraries = $derived(form?.sections.find((s) => s.path === 'libraries')?.fields[0])
  const enc0re = $derived(form?.sections.find((s) => s.path === 'enc0re')?.fields[0])
  const own = $derived((valueOf(ownTokens, edits) ?? []) as UserToken[])
  const assigned = $derived(
    Object.fromEntries(
      (form?.sections.find((s) => s.path === 'tracker')?.groups ?? []).flatMap((g) =>
        fieldsOf(g)
          .filter((f) => f.key === 'nfo_template')
          .map((f) => [g.title, f]),
      ),
    ),
  )
</script>

<svelte:window {onkeydown} />

{#snippet clientTest(client: Group)}
  {#if name && client.path.startsWith('torrent_client.')}<ClientTest {name} {client} edits={edit.get()} />{/if}
{/snippet}

{#snippet fields(group: Group)}
  {#if name}
    <SettingGroup
      {group}
      bind:edits={() => drafts.for(name), (next) => drafts.set(name, next)}
      filtering={Boolean(needle)}
      footer={clientTest}
    />
  {/if}
{/snippet}

<div class="grid items-start gap-x-6 gap-y-4 md:grid-cols-[12rem_minmax(0,1fr)]">
  <!-- part of the page, not a box on it: short enough that only a low window has to scroll it -->
  <div class="flex flex-col gap-3 md:sticky md:top-4 md:max-h-[calc(100dvh-2rem)]" inert={layout.maximized}>
    {#if form}
      <Input
        data-find
        type="search"
        class="shrink-0"
        aria-label="Find a setting"
        placeholder="Find a setting"
        bind:value={filter}
      />
    {/if}
    <select
      class="rounded-md border border-input bg-transparent dark:bg-input/30 px-2 py-1.5 md:hidden"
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
    <nav class="hidden min-h-0 divide-y overflow-y-auto [scrollbar-width:thin] md:block" aria-label="Settings sections">
      {#each areas as area (area.title)}
        <div class="py-1.5 first:pt-0 last:pb-0">
          <h2 class="sr-only">{area.title}</h2>
          <ul>
            {#each area.entries as entry (entry.id)}
              {const current = $derived(!needle && section === entry.id)}
              {const count = $derived(countEdits(form?.sections.find((s) => s.path === entry.id)))}
              <li>
                <a
                  href={router.href('settings', entry.id)}
                  class={[
                    'flex items-center rounded-md px-2.5 py-1 hover:bg-accent [@media(height<50rem)]:py-px',
                    current ? 'bg-primary/15 font-semibold' : 'text-muted-foreground hover:text-foreground',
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
    {#if loadError && !['profiles', 'access', 'backup', 'logs', 'about', 'appearance'].includes(section)}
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
      <ApiKeySettings profile={name} />
    {:else if section === 'backup'}
      <BackupSettings />
      {#if name}<StorageSettings profile={name} />{/if}
    {:else if section === 'logs'}
      <LogSettings profile={name} />
    {:else if section === 'about'}
      <AboutSettings />
    {:else if section === 'appearance'}
      <AppearanceSettings />
    {:else if section === 'profiles' && name && info}
      <ProfileList current={name} names={info.profiles} />
    {:else if section === 'check' && name && info}
      <ProfileCheck {name} {info} />
    {:else if open}
      <section class="space-y-4" aria-label={open.title}>
        <h2 class="text-base font-semibold">{open.title}</h2>
        {#if !name}<!-- there is no form without a profile -->
        {:else if section === 'tracker'}
          <TrackerSettings profile={name} group={open} bind:edits={edit.get, edit.set} {trackers} />
        {:else if section === 'image_hosts'}
          <ImageHostSettings profile={name} group={open} bind:edits={edit.get, edit.set} />
        {:else if section === 'movie_management' || section === 'series_management'}
          {#key section}<NameSettings profile={name} group={open} bind:edits={edit.get, edit.set} {own} />{/key}
        {:else if section === 'global_management'}
          <NamingRules profile={name} group={open} bind:edits={edit.get, edit.set} />
        {:else if section === 'template_settings'}
          <TemplateSettings
            profile={name}
            group={open}
            bind:edits={edit.get, edit.set}
            {own}
            {assigned}
            {trackers}
            onchanged={load}
          />
        {:else if section === 'user_tokens' && ownTokens}
          <SettingsCard title="Your tokens" note="Text you use in many names or NFOs, written once and kept here.">
            <UserTokensInput
              value={own}
              onchange={(value) => {
                if (JSON.stringify(value) === JSON.stringify(ownTokens.value)) delete edits[ownTokens.path]
                else edits[ownTokens.path] = value
              }}
            />
          </SettingsCard>
        {:else if section === 'libraries' && libraries}
          <SettingsCard
            title="What your files are"
            note="A release that one of these has in its library gets its title and IDs from there. Everything else is searched for on TMDB. They are asked from top to bottom."
          >
            <LibrariesInput
              value={(valueOf(libraries, edits) ?? []) as Site[]}
              onchange={(value) => {
                if (JSON.stringify(value) === JSON.stringify(libraries.value)) delete edits[libraries.path]
                else edits[libraries.path] = value
              }}
            />
          </SettingsCard>
        {:else if section === 'enc0re' && enc0re}
          <SettingsCard
            title="Your group's claims"
            note="Before an upload, NfoForge asks each site whether somebody else has claimed the release. Make the token on the site, under Account > API tokens."
          >
            <LibrariesInput
              enc0re
              value={(valueOf(enc0re, edits) ?? []) as Site[]}
              onchange={(value) => {
                if (JSON.stringify(value) === JSON.stringify(enc0re.value)) delete edits[enc0re.path]
                else edits[enc0re.path] = value
              }}
            />
          </SettingsCard>
        {:else}
          {@render fields(open)}
          {#if section === 'general'}
            <SendFolderTest
              {name}
              folder={String(
                valueOf(
                  open.fields.find((f) => f.path === 'general.send_folder'),
                  edits,
                ) ?? '',
              )}
            />
            <WebhookTest
              {name}
              set={Boolean(open.fields.find((f) => f.path === 'general.webhook_url')?.set)}
              unsaved={'general.webhook_url' in edits}
            />
          {/if}
        {/if}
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

    {#if (changed || error) && !layout.maximized}
      <div
        class="sticky bottom-4 z-20 flex flex-wrap items-center gap-3 rounded-lg border border-primary/40 bg-card px-4 py-3 shadow-lg"
      >
        <Button onclick={save} disabled={busy || !changed || !form}>
          {busy ? 'Saving…' : `Save ${changed} change${changed === 1 ? '' : 's'}`}
        </Button>
        <Button variant="ghost" onclick={discard} disabled={busy}>Discard</Button>
        {#if conflict}<Button variant="secondary" onclick={load}>Reload, keeping my changes</Button>{/if}
        {#if error}
          <p class="text-destructive" role="alert">{error}</p>
        {/if}
      </div>
    {/if}
  </div>
</div>
