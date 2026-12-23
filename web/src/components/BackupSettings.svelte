<script lang="ts">
  // Every profile and NFO template as a ZIP, and bringing one back, on this machine or another.
  import { Button } from '$lib/components/ui/button'
  import { api, type BackupContents, type NameConflict } from '$lib/api'
  import SettingsCard from './SettingsCard.svelte'

  const POLICIES: { value: NameConflict; label: string }[] = [
    { value: 'keep_both', label: 'Keep both; the one from the backup gets a number' },
    { value: 'skip', label: 'Keep what is here' },
    { value: 'replace', label: 'Take the one from the backup; a copy of the old one is kept' },
  ]
  const WHAT: Record<BackupContents['entries'][number]['what'], string> = {
    new: 'new',
    renamed: 'new, beside yours',
    skipped: 'left out, you have one',
    replaced: 'replaces yours',
    unchanged: 'the same as yours',
  }

  let credentials = $state(false)
  let conflict = $state<NameConflict>('keep_both')
  let input = $state<HTMLInputElement>()
  let zip = $state<File | null>(null)
  let contents = $state<BackupContents | null>(null)
  let said = $state('')
  let error = $state('')
  let busy = $state('')

  async function act(what: string, call: () => Promise<void>) {
    busy = what
    error = ''
    try {
      await call()
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = ''
    }
  }

  const save = () =>
    act('save', async () => {
      const url = URL.createObjectURL(await api.backup(credentials))
      const link = document.createElement('a')
      link.href = url
      link.download = `nfoforge-backup-${new Date().toLocaleDateString('sv')}.zip`
      link.click()
      setTimeout(() => URL.revokeObjectURL(url), 60_000)
    })

  const read = () =>
    act('read', async () => {
      contents = null
      said = ''
      if (zip) contents = await api.readBackup(zip, conflict)
    })

  const restore = () =>
    act('restore', async () => {
      if (!zip) return
      said = (await api.restoreBackup(zip, conflict)).said
      zip = contents = null
    })

  function pick(e: Event & { currentTarget: HTMLInputElement }) {
    zip = e.currentTarget.files?.[0] ?? null
    e.currentTarget.value = '' // so the same file can be picked again
    if (zip) void read()
  }
</script>

<div class="space-y-5">
  <SettingsCard title="Save a backup" note="Every profile with its presets, and every NFO template, in one ZIP.">
    <div class="space-y-4">
      <div>
        <label class="flex items-center gap-2">
          <input type="checkbox" class="size-4 accent-primary" bind:checked={credentials} />With keys, passwords and the
          plugins' settings
        </label>
        <p class={['mt-1 pl-6 text-xs', credentials ? 'text-warning' : 'text-muted-foreground']}>
          {credentials
            ? 'The file is not encrypted: whoever has it has your tracker accounts.'
            : 'Without them you fill your keys in again after bringing it back.'}
        </p>
      </div>
      <p class="text-xs text-muted-foreground">
        Not in it: saved releases, plugins, the trackers' login cookies, and this page's login and API key.
      </p>
      <Button disabled={Boolean(busy)} onclick={save}>{busy === 'save' ? 'Saving…' : 'Save a backup'}</Button>
    </div>
  </SettingsCard>

  <SettingsCard title="Bring a backup back" note="From this page, or a configuration an older NfoForge exported.">
    <div class="space-y-4">
      <input
        bind:this={input}
        type="file"
        accept=".zip"
        class="sr-only"
        tabindex="-1"
        aria-label="Backup ZIP"
        onchange={pick}
      />
      <Button variant="outline" disabled={Boolean(busy)} onclick={() => input?.click()}>
        {busy === 'read' ? 'Reading it…' : 'Choose a backup…'}
      </Button>
      {#if zip && contents}
        <fieldset class="space-y-2">
          <legend class="text-sm font-medium">When you have one by the same name</legend>
          {#each POLICIES as policy (policy.value)}
            <label class="flex items-center gap-2">
              <input
                type="radio"
                class="accent-primary"
                value={policy.value}
                bind:group={conflict}
                onchange={() => read()}
              />{policy.label}
            </label>
          {/each}
        </fieldset>
        <div class="rounded-md border">
          <p class="border-b bg-muted/40 px-3 py-2 text-sm wrap-anywhere">
            {zip.name}{contents.made_by ? `, from NfoForge ${contents.made_by}` : ''}, {contents.credentials
              ? 'with credentials'
              : 'without credentials'}
          </p>
          <ul class="divide-y text-sm">
            {#each contents.entries as entry (entry.kind + entry.name)}
              <li class="flex flex-wrap gap-x-3 px-3 py-1.5">
                <span class="text-muted-foreground">{entry.kind}</span>
                <span class="min-w-0 flex-1 basis-40 wrap-anywhere">{entry.becomes}</span>
                <span class={entry.what === 'replaced' ? 'text-warning' : 'text-muted-foreground'}>
                  {WHAT[entry.what]}
                </span>
              </li>
            {/each}
          </ul>
        </div>
        <p class="text-xs text-muted-foreground">
          The working folder and the paths of programs are left empty, as they may be others here.
        </p>
        <Button disabled={Boolean(busy)} onclick={restore}>
          {busy === 'restore' ? 'Bringing it back…' : 'Bring it back'}
        </Button>
      {/if}
      {#if said}
        <div role="status" class="space-y-3">
          <pre class="rounded-md border bg-muted/40 p-3 text-xs wrap-anywhere whitespace-pre-wrap">{said}</pre>
          <Button size="sm" onclick={() => location.reload()}>Reload the page to use it</Button>
        </div>
      {/if}
    </div>
  </SettingsCard>
  {#if error}<p class="text-sm text-destructive" role="alert">{error}</p>{/if}
</div>
