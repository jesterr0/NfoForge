<script lang="ts">
  // The plugins: what each adds to this profile, what the repositories have, and the repositories. A change waits for
  // the next start, which this page can ask for.
  import RefreshCwIcon from '@lucide/svelte/icons/refresh-cw'
  import { onMount } from 'svelte'
  import { Badge } from '$lib/components/ui/badge'
  import { Button } from '$lib/components/ui/button'
  import {
    api,
    type Catalog,
    type CatalogPlugin,
    type InstalledPlugin,
    type InstalledPlugins,
    type PluginAction,
    type PluginInfo,
    type Plugins,
    type ZipDetails,
  } from '$lib/api'
  import { pluginUpdates } from '$lib/plugin-updates.svelte'
  import { comesBack } from '$lib/restart'
  import { router } from '$lib/router.svelte'
  import Modal from './Modal.svelte'
  import PluginRepositories from './PluginRepositories.svelte'
  import Tabs from './Tabs.svelte'

  let { name }: { name: string } = $props()

  const id = $props.id()
  const TABS = [
    { name: 'installed', label: 'Installed' },
    { name: 'catalog', label: 'Available' },
    { name: 'repositories', label: 'Repositories' },
  ]
  let shown = $state('installed')

  let profile = $state<Plugins | null>(null)
  let store = $state<InstalledPlugins | null>(null)
  let catalog = $state<Catalog | null>(null)
  let error = $state('')
  let busy = $state('')
  let restarting = $state(false)
  let file = $state<HTMLInputElement>()

  // what is asked about before it happens
  let installing = $state<CatalogPlugin | null>(null)
  let removing = $state<InstalledPlugin | null>(null)
  let zip = $state<{ file: File; details: ZipDetails } | null>(null)

  let confirming = $state<{ info: PluginInfo; action: PluginAction } | null>(null)
  let done = $state<{ id: string; message: string } | null>(null)

  async function run(info: PluginInfo, action: PluginAction) {
    done = null
    const result = await act('action', () => api.runPluginAction(name, info.id!, action.name))
    if (result) done = { id: info.id!, message: result.message }
  }

  const frozen = $derived(!store?.may_change || Boolean(store.dev_folders.length))
  const updates = $derived((catalog?.plugins ?? []).filter((plugin) => plugin.state === 'update'))

  type Row = { key: string; info?: PluginInfo; own?: InstalledPlugin }
  // the profile says what a plugin does, the plugins folder what can be done with it
  const rows = $derived.by((): Row[] => {
    const own = new Map((store?.plugins ?? []).map((plugin) => [plugin.plugin_id, plugin]))
    const listed: Row[] = (profile?.enabled ? profile.plugins : []).map((info, index) => {
      const row = { key: `${index}-${info.id ?? info.name}`, info, own: info.id ? own.get(info.id) : undefined }
      if (info.id) own.delete(info.id)
      return row
    })
    return [...listed, ...[...own.values()].map((plugin) => ({ key: plugin.plugin_id, own: plugin }))]
  })

  async function act<T>(what: string, call: () => Promise<T>): Promise<T | undefined> {
    if (busy) return
    busy = what
    error = ''
    try {
      return await call()
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = ''
    }
  }

  async function change(what: string, call: () => Promise<InstalledPlugins>) {
    const result = await act(what, call)
    if (result) store = result
  }

  const look = (fresh = false) =>
    act('look', async () => {
      catalog = await api.pluginCatalog(fresh)
    })

  $effect(() => {
    if (!pluginUpdates.wanted) return
    pluginUpdates.wanted = false
    shown = 'catalog'
  })
  // the side menu's notice keeps up with what was read or changed here
  $effect(() => {
    if (catalog && store) void pluginUpdates.look(name)
  })

  onMount(() => {
    void act('load', async () => {
      ;[profile, store] = await Promise.all([api.plugins(name), api.installedPlugins()])
    }).then(() => look())
  })

  async function pickZip(e: Event & { currentTarget: HTMLInputElement }) {
    const chosen = e.currentTarget.files?.[0]
    // the same file can be chosen again after it was changed
    e.currentTarget.value = ''
    if (!chosen) return
    const details = await act('zip', () => api.inspectPlugin(chosen))
    if (details) zip = { file: chosen, details }
  }

  async function restart() {
    const before = await act('restart', async () => {
      const { started } = await api.health()
      await api.restart()
      return started
    })
    if (before === undefined) return
    restarting = true
    if (await comesBack(before)) return
    restarting = false
    error = 'NfoForge did not come back within a minute. Start it again where you started it.'
  }

  const STATUS: Record<PluginInfo['status'], [string, string]> = {
    loaded: ['Loaded', 'text-success'],
    failed: ['Failed to load', 'text-destructive'],
    missing: ['Not loaded', 'text-warning'],
  }
  function status({ info, own }: Row): [string, string] {
    if (own?.change?.kind === 'remove') return ['Removed at the next start', 'text-warning']
    if (own?.change) return [`${own.change.version || 'Installed'} at the next start`, 'text-warning']
    if (own && !own.enabled) return ['Off', 'text-muted-foreground']
    if (info) return STATUS[info.status]
    return own?.problem ? STATUS.failed : ['Not loaded', 'text-muted-foreground']
  }

  const LABELS: Partial<Record<CatalogPlugin['state'], string>> = {
    current: 'Installed',
    elsewhere: 'Installed from elsewhere',
    unfit: 'Does not fit',
  }
  const waiting = (plugin: CatalogPlugin) =>
    store?.plugins.some((own) => own.plugin_id === plugin.id && own.change?.kind === 'install')
  const verb = (plugin: CatalogPlugin) =>
    plugin.state === 'update' ? 'Update' : plugin.state === 'replace' ? 'Replace' : 'Install'
</script>

{#if error}
  <p class="rounded-md border border-destructive/40 bg-destructive/5 p-3 text-destructive" role="alert">{error}</p>
{/if}

{#if store?.restart_needed || restarting}
  <div class="flex flex-wrap items-center gap-3 rounded-md border border-warning/40 bg-warning/5 p-3" role="status">
    <p class="min-w-0 flex-1 basis-60">
      {restarting ? 'NfoForge is starting again…' : 'Your changes to plugins happen when NfoForge is started again.'}
    </p>
    {#if store?.can_restart && store.may_change}
      <Button size="sm" disabled={Boolean(busy) || restarting} onclick={restart}>Restart now</Button>
    {/if}
  </div>
{/if}
{#each store?.problems ?? [] as problem (problem)}
  <p class="rounded-md border border-destructive/40 bg-destructive/5 p-3 text-destructive" role="alert">
    A change to a plugin failed as NfoForge started, and is tried again next time. {problem}
  </p>
{/each}
{#if store && !store.may_change}
  <p class="rounded-md border p-3 text-muted-foreground">
    To change plugins from another device, <a class="underline" href={router.href('settings', 'access')}>
      set a login first
    </a>: a plugin is code that runs as NfoForge.
  </p>
{:else if store?.dev_folders.length}
  <p class="rounded-md border p-3 text-muted-foreground">
    Plugins are loaded from a development folder, which is left alone:
    <span class="font-mono break-all">{store.dev_folders.join(', ')}</span>
  </p>
{/if}

<div class="overflow-clip rounded-lg border bg-card">
  <Tabs items={TABS} bind:value={shown} label="Plugins" prefix="{id}-tab">
    {#snippet tab(item)}
      {item.label}
      {#if item.name === 'catalog' && updates.length}
        <Badge class="ml-1">{updates.length}<span class="sr-only"> to update</span></Badge>
      {/if}
    {/snippet}
  </Tabs>

  <div role="tabpanel" id="{id}-panel" aria-labelledby="{id}-tab-{shown}" aria-busy={Boolean(busy)}>
    {#if shown === 'installed'}
      {#if profile && !profile.enabled}
        <p class="border-b p-4">
          Plugins are off in this profile. Turn on <strong>Enable plugins</strong> under
          <a class="underline" href={router.href('settings', 'general')}>General</a>.
        </p>
      {/if}
      {#if profile?.input?.problem}
        <p class="border-b p-4 text-warning" role="alert">{profile.input.problem}</p>
      {/if}
      {#if store && profile}
        <ul class="divide-y">
          {#each rows as row (row.key)}
            {const [text, color] = $derived(status(row))}
            {const title = $derived(row.info?.name ?? row.own?.name ?? '')}
            {const version = $derived(row.own?.version || row.info?.version)}
            {const problem = $derived(row.info?.problem ?? row.own?.problem)}
            <li class="space-y-1.5 p-4">
              <p class="flex flex-wrap items-baseline gap-x-2">
                <span class="font-medium break-all">{title}</span>
                <span class="text-sm text-muted-foreground">{version}</span>
                <span class={['ml-auto text-sm', color]}>{text}</span>
              </p>
              {#if row.info?.description}<p>{row.info.description}</p>{/if}
              {#if problem}<p class="break-words whitespace-pre-wrap">{problem}</p>{/if}
              {#if row.info?.provides.length}
                <p class="text-sm text-muted-foreground">Provides: {row.info.provides.join(', ')}</p>
              {/if}
              {#if row.info?.picked_for.length}
                <p class="text-sm text-muted-foreground">Picked for: {row.info.picked_for.join(', ')}</p>
              {/if}
              {#if row.info?.actions.length}
                {const info = $derived(row.info)}
                <div class="flex flex-wrap items-center gap-2">
                  {#each info.actions as action (action.name)}
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={Boolean(busy)}
                      aria-label="{action.label} ({title})"
                      onclick={() => (action.confirm ? (confirming = { info, action }) : run(info, action))}
                    >
                      {action.label}
                    </Button>
                  {/each}
                  <p class="text-sm" role="status">{done?.id === info.id ? done?.message : ''}</p>
                </div>
              {/if}
              {#if row.own}
                <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <p class="min-w-0 flex-1 basis-40 text-xs break-all text-muted-foreground">
                    {row.own.shipped
                      ? 'Comes with NfoForge'
                      : row.own.source
                        ? `From ${row.own.source}`
                        : row.own.folder && `In the folder ${row.own.folder}`}
                  </p>
                  {#if row.own.change}
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={Boolean(busy) || frozen}
                      aria-label="Take back the change to {title}"
                      onclick={() => change('back', () => api.takeBackPlugin(row.own!.plugin_id))}
                    >
                      Take back
                    </Button>
                  {:else}
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={Boolean(busy) || frozen}
                      aria-label="Turn {row.own.enabled ? 'off' : 'on'} {title}"
                      onclick={() => change('enable', () => api.enablePlugin(row.own!.plugin_id, !row.own!.enabled))}
                    >
                      {row.own.enabled ? 'Turn off' : 'Turn on'}
                    </Button>
                    {#if !row.own.shipped}
                      <Button
                        variant="ghost"
                        size="sm"
                        disabled={Boolean(busy) || frozen}
                        aria-label="Remove {title}"
                        onclick={() => (removing = row.own!)}
                      >
                        Remove
                      </Button>
                    {/if}
                  {/if}
                </div>
              {:else if row.info?.source}
                <p class="font-mono text-xs break-all text-muted-foreground">{row.info.source}</p>
              {/if}
            </li>
          {:else}
            <li class="p-4 text-muted-foreground">No plugins yet.</li>
          {/each}
        </ul>
        <div class="flex flex-wrap items-center gap-3 border-t p-4">
          <input
            bind:this={file}
            type="file"
            accept=".zip"
            class="sr-only"
            tabindex="-1"
            aria-label="Plugin ZIP"
            onchange={pickZip}
          />
          <Button variant="outline" size="sm" disabled={Boolean(busy) || frozen} onclick={() => file?.click()}>
            {busy === 'zip' ? 'Reading the ZIP…' : 'Install from a ZIP…'}
          </Button>
          <p class="min-w-0 flex-1 basis-60 text-xs text-muted-foreground">
            They are kept in <span class="font-mono break-all">{profile.folders.join(', ')}</span>. One that is replaced
            or removed goes to <span class="font-mono">old_plugins</span> there.
          </p>
        </div>
      {:else if !error}
        <p class="p-4 text-muted-foreground" role="status">Loading…</p>
      {/if}
    {:else if shown === 'catalog'}
      {#if catalog && !catalog.repositories.length}
        <div class="space-y-3 p-4">
          <p>There is no plugin repository yet. Add the address of one to install and update its plugins from here.</p>
          <Button variant="outline" size="sm" onclick={() => (shown = 'repositories')}>Add a repository</Button>
        </div>
      {:else if catalog}
        <div class="flex flex-wrap items-center gap-3 border-b p-4">
          <p class="min-w-0 flex-1 basis-60 text-sm text-muted-foreground" role="status">
            {busy === 'look'
              ? 'Reading the repositories…'
              : updates.length
                ? `${updates.length} update${updates.length === 1 ? '' : 's'} available.`
                : 'No updates for your plugins.'}
          </p>
          <Button variant="outline" size="sm" disabled={Boolean(busy)} onclick={() => look(true)}>
            <RefreshCwIcon class={busy === 'look' ? 'motion-safe:animate-spin' : ''} />Refresh
          </Button>
        </div>
        {#each catalog.repositories.filter((r) => r.problem) as repository (repository.url)}
          <p class="border-b p-4 text-destructive" role="alert">{repository.name}: {repository.problem}</p>
        {/each}
        <ul class="divide-y">
          {#each catalog.plugins as plugin (`${plugin.repository} ${plugin.id}`)}
            <li class="space-y-1.5 p-4">
              <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
                <p class="min-w-0 flex-1 basis-48">
                  <span class="font-medium break-all">{plugin.name}</span>
                  <span class="text-sm text-muted-foreground">
                    {plugin.state === 'update' ? `${plugin.installed} → ` : ''}{plugin.version ?? ''}
                  </span>
                </p>
                {#if waiting(plugin)}
                  <span class="text-sm text-warning">At the next start</span>
                {:else if LABELS[plugin.state]}
                  <span class="text-sm text-muted-foreground">{LABELS[plugin.state]}</span>
                {:else}
                  <Button
                    size="sm"
                    variant={plugin.state === 'update' ? 'default' : 'outline'}
                    disabled={Boolean(busy) || frozen}
                    aria-label="{verb(plugin)} {plugin.name}"
                    onclick={() => (installing = plugin)}
                  >
                    {verb(plugin)}
                  </Button>
                {/if}
              </div>
              {#if plugin.summary}<p>{plugin.summary}</p>{/if}
              {#if plugin.newer}<p class="text-sm text-warning">{plugin.newer}.</p>{/if}
              <p class="text-xs text-muted-foreground">
                {plugin.author ? `${plugin.author}, ` : ''}{plugin.repository_name}
                {#if plugin.homepage}
                  · <a class="underline" href={plugin.homepage} target="_blank" rel="noreferrer">Homepage</a>
                {/if}
              </p>
            </li>
          {:else}
            <li class="p-4 text-muted-foreground">The repositories have no plugins for NfoForge.</li>
          {/each}
        </ul>
      {:else}
        <p class="p-4 text-muted-foreground" role="status">{error ? '' : 'Loading…'}</p>
      {/if}
    {:else}
      <PluginRepositories bind:catalog may_change={Boolean(store?.may_change)} />
    {/if}
  </div>
</div>

{#if installing}
  {const plugin = $derived(installing)}
  <Modal title="{verb(plugin)} {plugin.name} {plugin.version}" onclose={() => (installing = null)}>
    <div class="space-y-3 overflow-y-auto p-4">
      <p>
        From <span class="font-mono text-sm break-all">{plugin.repository}</span>. A plugin runs as NfoForge does, with
        your files and tracker logins: go on only if you trust its maker.
      </p>
      {#if plugin.state === 'replace'}
        <p class="text-warning">
          It replaces the one you installed by hand, which is kept in <span class="font-mono">old_plugins</span>.
        </p>
      {/if}
      {#if plugin.changes}
        <h2 class="text-sm font-medium">What changed</h2>
        <p class="text-sm break-words whitespace-pre-wrap">{plugin.changes}</p>
      {/if}
    </div>
    <div class="flex justify-end gap-2 border-t p-4">
      <Button variant="outline" onclick={() => (installing = null)}>Cancel</Button>
      <Button
        onclick={() => {
          void change('install', () => api.installPlugin(plugin.repository, plugin.id, plugin.version!))
          installing = null
        }}
      >
        {verb(plugin)}
      </Button>
    </div>
  </Modal>
{/if}

{#if zip}
  {const { file, details } = $derived(zip)}
  <Modal title="Install {details.name} {details.version}" onclose={() => (zip = null)}>
    <div class="space-y-3 overflow-y-auto p-4">
      <p class="font-mono text-sm break-all">{details.plugin_id}</p>
      {#if details.replaces !== null}
        <p class="text-warning">
          It replaces the installed one{details.replaces ? ` (${details.replaces})` : ''}, which is kept in
          <span class="font-mono">old_plugins</span>.
        </p>
      {/if}
      <p>
        A plugin runs as NfoForge does, with your files and tracker logins: go on only if you trust its maker. One from
        a ZIP is not updated by a repository.
      </p>
    </div>
    <div class="flex justify-end gap-2 border-t p-4">
      <Button variant="outline" onclick={() => (zip = null)}>Cancel</Button>
      <Button
        onclick={() => {
          void change('zip', () => api.installPluginZip(file, details.sha256))
          zip = null
        }}
      >
        Install
      </Button>
    </div>
  </Modal>
{/if}

{#if confirming}
  {const { info, action } = $derived(confirming)}
  <Modal title="{action.label} ({info.name})" onclose={() => (confirming = null)}>
    <p class="p-4">{action.confirm}</p>
    <div class="flex justify-end gap-2 border-t p-4">
      <Button variant="outline" onclick={() => (confirming = null)}>Cancel</Button>
      <Button
        onclick={() => {
          void run(info, action)
          confirming = null
        }}
      >
        {action.label}
      </Button>
    </div>
  </Modal>
{/if}

{#if removing}
  {const plugin = $derived(removing)}
  <Modal title="Remove {plugin.name}?" onclose={() => (removing = null)}>
    <p class="p-4">
      It is moved to <span class="font-mono">old_plugins</span> in the plugins folder when NfoForge is started again. Profiles
      that use it go without it.
    </p>
    <div class="flex justify-end gap-2 border-t p-4">
      <Button variant="outline" onclick={() => (removing = null)}>Cancel</Button>
      <Button
        variant="destructive"
        onclick={() => {
          void change('remove', () => api.removePlugin(plugin.plugin_id))
          removing = null
        }}
      >
        Remove
      </Button>
    </div>
  </Modal>
{/if}
