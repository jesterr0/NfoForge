<script lang="ts">
  // The first start, or the first after an update: what `nfoforge setup` does, without a command line.
  import { Button } from '$lib/components/ui/button'
  import { api, type Profiles } from '$lib/api'
  import { router } from '$lib/router.svelte'
  import PathInput from '../components/PathInput.svelte'

  let { info, onready }: { info: Profiles; onready: () => Promise<void> } = $props()

  const fresh = $derived(info.setup === 'new')
  let importing = $state(false)
  let from = $state('')
  let busy = $state(false)
  let error = $state('')

  async function run(e: SubmitEvent) {
    e.preventDefault()
    busy = true
    error = ''
    try {
      const { said, needed } = await api.setup(importing ? from.trim() : '')
      // it went through what it could, and says there what it could not
      if (needed) error = said
      else {
        const first = fresh && !importing
        await onready()
        if (first) router.go('settings', 'tracker')
      }
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }
</script>

<form class="max-w-2xl space-y-4 rounded-xl border bg-card p-4" onsubmit={run}>
  <h2 class="text-base font-semibold">{fresh ? 'Welcome to NfoForge' : 'NfoForge was updated'}</h2>
  <p>
    {#if fresh}
      This makes your first profile, which holds your trackers, templates and other settings. Next you fill in the
      trackers you upload to.
    {:else}
      Your profiles were made by an older version and have to be brought up to date. A copy of each is kept in
      <span class="font-mono">old_configs</span>. The older version cannot open them after this.
    {/if}
  </p>
  <p class="text-sm text-muted-foreground">
    Everything is kept in <span class="font-mono wrap-anywhere">{info.paths.data_folder}</span>
  </p>
  {#if fresh}
    <label class="flex w-fit items-center gap-2">
      <input type="checkbox" class="size-4 accent-primary" bind:checked={importing} />
      <span>Bring my settings from an older NfoForge</span>
    </label>
    {#if importing}
      <div class="space-y-1.5">
        <label for="setup-from" class="text-sm font-medium">Folder it is in</label>
        <PathInput id="setup-from" pick="folder" bind:value={from} />
        <p class="text-sm text-muted-foreground">Copied, so that folder stays as it is.</p>
      </div>
    {/if}
  {/if}
  {#if error}<p class="wrap-anywhere whitespace-pre-wrap text-destructive" role="alert">{error}</p>{/if}
  <Button type="submit" disabled={busy || (importing && !from.trim())}>
    {busy ? 'Setting up…' : fresh ? 'Set up NfoForge' : 'Update my profiles'}
  </Button>
</form>
