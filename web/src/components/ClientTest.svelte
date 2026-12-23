<script lang="ts">
  // Logs in to a torrent client with what is on the form, saved or not.
  import { Button } from '$lib/components/ui/button'
  import { api, type SettingGroup } from '$lib/api'

  let { name, client, edits }: { name: string; client: SettingGroup; edits: Record<string, unknown> } = $props()

  let busy = $state(false)
  let said = $state<{ text: string; failed: boolean; about: string } | null>(null)

  const changes = $derived(
    Object.fromEntries(Object.entries(edits).filter(([path]) => path.startsWith(`${client.path}.`))),
  )
  // an answer is about what was on the form then
  const about = $derived(JSON.stringify(changes))
  const shown = $derived(said?.about === about ? said : null)

  async function test() {
    const asked = about
    busy = true
    said = null
    try {
      const { found } = await api.testClient(name, client.path.split('.')[1], $state.snapshot(changes))
      said = { text: found, failed: false, about: asked }
    } catch (err) {
      said = { text: err instanceof Error ? err.message : String(err), failed: true, about: asked }
    } finally {
      busy = false
    }
  }
</script>

<div class="flex flex-wrap items-center gap-3 border-t px-4 py-3">
  <Button variant="outline" size="sm" disabled={busy} onclick={test}>
    {busy ? 'Testing…' : `Test ${client.title}`}
  </Button>
  <p
    class={['min-w-0 text-sm break-words', shown?.failed ? 'text-destructive' : 'text-muted-foreground']}
    role="status"
  >
    {shown?.text ?? ''}
  </p>
</div>
