<script lang="ts">
  // Editing the profile, one section at a time. Save sends only what changed; the server refuses a change that would
  // stop the profile loading, and keeps a copy of the file before writing it.
  import CircleAlertIcon from '@lucide/svelte/icons/circle-alert'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, ApiError, type SettingGroup as Group, type SettingsForm } from '$lib/api'
  import SettingGroup from '../components/SettingGroup.svelte'

  let { name }: { name: string } = $props()

  let form = $state<SettingsForm | null>(null)
  let loadError = $state('')
  let edits = $state<Record<string, unknown>>({})
  let section = $state('')
  let filter = $state('')
  let busy = $state(false)
  let error = $state('')
  let conflict = $state(false)
  let saved = $state('')

  const changed = $derived(Object.keys(edits).length)
  const needle = $derived(filter.trim().toLowerCase())
  const match = (label: string, path: string) =>
    !needle || label.toLowerCase().includes(needle) || path.toLowerCase().includes(needle)
  const shown = (g: Group): boolean =>
    g.fields.some((f) => match(f.label, f.path)) || g.groups.some((child) => shown(child))
  const countEdits = (g: Group): number =>
    g.fields.filter((f) => f.path in edits).length + g.groups.reduce((n, child) => n + countEdits(child), 0)
  const visible = $derived(
    form ? (needle ? form.sections.filter(shown) : form.sections.filter((s) => s.path === section)) : [],
  )

  async function load() {
    loadError = ''
    try {
      form = await api.settings(name)
      if (!form.sections.some((s) => s.path === section)) section = form.sections[0]?.path ?? ''
      edits = {}
      conflict = false
      error = ''
    } catch (err) {
      loadError = err instanceof Error ? err.message : String(err)
    }
  }

  $effect(() => {
    load()
  })

  async function save() {
    if (!form || !changed) return
    busy = true
    error = ''
    saved = ''
    try {
      const result = await api.saveSettings(name, form.version, $state.snapshot(edits))
      form = result
      edits = {}
      saved = result.changed.length
        ? `Saved ${result.changed.length} setting${result.changed.length === 1 ? '' : 's'}. The previous file is at ${result.backup}.`
        : 'Nothing had changed.'
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
      conflict = err instanceof ApiError && err.status === 409
    } finally {
      busy = false
    }
  }

  // leaving with unsaved changes asks first
  $effect(() => {
    if (!changed) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  })
</script>

{#if loadError}
  <p class="rounded-md border border-destructive/40 bg-destructive/5 p-3 text-destructive" role="alert">{loadError}</p>
{:else if !form}
  <p class="text-muted-foreground" role="status">Loading…</p>
{:else}
  <div class="space-y-4">
    <p class="text-muted-foreground">
      <span class="font-mono break-all">{form.path}</span>. If the desktop app has this profile open, close it first: it
      saves its own copy over the file.
    </p>
    {#if form.problem}
      <p class="flex gap-2 rounded-md border border-destructive/40 bg-destructive/5 p-3 text-destructive" role="alert">
        <CircleAlertIcon class="mt-0.5 size-4 shrink-0" />
        <span>This profile does not load as it is: {form.problem}</span>
      </p>
    {/if}

    <div class="flex flex-wrap items-center gap-2">
      <label for="settings-filter" class="sr-only">Find a setting</label>
      <Input id="settings-filter" placeholder="Find a setting" class="max-w-xs" bind:value={filter} />
      {#if !needle}
        <nav class="flex flex-wrap gap-1" aria-label="Sections">
          {#each form.sections as s (s.path)}
            <button
              type="button"
              class={[
                'rounded-md px-2.5 py-1 text-sm',
                s.path === section ? 'bg-accent font-medium' : 'text-muted-foreground hover:bg-accent',
              ]}
              aria-current={s.path === section ? 'true' : undefined}
              onclick={() => (section = s.path)}
            >
              {s.title}{#if countEdits(s)}<span class="ml-1 text-primary">•</span>{/if}
            </button>
          {/each}
        </nav>
      {/if}
    </div>

    {#each visible as s (s.path)}
      <section class="space-y-4" aria-label={s.title}>
        {#if needle}<h2 class="font-semibold">{s.title}</h2>{/if}
        <SettingGroup group={s} bind:edits {match} filtering={Boolean(needle)} />
      </section>
    {:else}
      <p class="text-muted-foreground">No setting matches “{filter}”.</p>
    {/each}

    <div class="sticky bottom-0 flex flex-wrap items-center gap-3 border-t bg-background py-3">
      <Button onclick={save} disabled={busy || !changed}>
        {busy ? 'Saving…' : changed ? `Save ${changed} change${changed === 1 ? '' : 's'}` : 'Save'}
      </Button>
      <Button variant="ghost" onclick={() => (edits = {})} disabled={busy || !changed}>Discard</Button>
      {#if conflict}<Button variant="secondary" onclick={load}>Reload</Button>{/if}
      {#if error}
        <p class="text-destructive" role="alert">{error}</p>
      {:else if saved}
        <p class="text-success" role="status">{saved}</p>
      {/if}
    </div>
  </div>
{/if}
