<script lang="ts">
  // The key a script or a torrent client starts drafts with. Shown once, when it is made.
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api } from '$lib/api'
  import Loader from './Loader.svelte'
  import SettingsCard from './SettingsCard.svelte'

  let { profile }: { profile: string | null } = $props()

  const id = $props.id()
  let key = $state('')
  let error = $state('')
  let said = $state('')
  let busy = $state(false)

  async function act(call: () => Promise<string>, reload: (quiet?: boolean) => void) {
    busy = true
    error = said = ''
    try {
      said = await call()
      reload(true)
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }

  const make = async () => {
    key = (await api.makeApiKey()).key
    return 'Copy it now: it is not shown again.'
  }
  const remove = async () => {
    await api.removeApiKey()
    key = ''
    return 'Removed. Scripts that send it are refused.'
  }

  const path = $derived(`/api/profiles/${encodeURIComponent(profile ?? 'PROFILE')}/drafts`)
  const example = $derived(
    `curl -H "X-Api-Key: ${key || 'KEY'}" --json '{"path": "/data/Movie.2024.1080p.mkv"}' ${location.origin}${path}`,
  )
</script>

<Loader load={api.apiKey}>
  {#snippet children(status, reload)}
    <SettingsCard
      title="API key"
      note="Lets a script put a release here as a draft. It can list and start drafts, nothing else: a draft it starts always waits for you."
    >
      <div class="space-y-4">
        {#if key}
          <div class="space-y-1.5">
            <label for="{id}-key" class="text-sm font-medium">Your key</label>
            <Input id="{id}-key" readonly class="font-mono" value={key} onfocus={(e) => e.currentTarget.select()} />
          </div>
        {:else}
          <p>{status.set ? 'There is a key. Only the one who copied it knows it.' : 'There is no key yet.'}</p>
        {/if}
        <div class="flex flex-wrap items-center gap-3">
          <Button disabled={busy} onclick={() => act(make, reload)}>
            {status.set ? 'Make a new one' : 'Make a key'}
          </Button>
          {#if status.set}
            <Button variant="outline" disabled={busy} onclick={() => act(remove, reload)}>Remove it</Button>
          {/if}
          <p class="text-sm text-muted-foreground" role="status">{said}</p>
          {#if error}<p class="text-sm text-destructive" role="alert">{error}</p>{/if}
        </div>
        {#if status.set}<p class="text-xs text-muted-foreground">A new key takes the place of the old one.</p>{/if}
        <div class="space-y-1.5">
          <p class="text-sm font-medium">Starting a draft with it</p>
          <code class="block rounded-md border bg-muted/40 p-3 text-xs break-all">{example}</code>
          <p class="text-xs text-muted-foreground">
            Next to <code>path</code> it takes <code>preset</code> and <code>trackers</code>. The path is the server's.
          </p>
        </div>
      </div>
    </SettingsCard>
  {/snippet}
</Loader>
