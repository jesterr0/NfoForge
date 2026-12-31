<script lang="ts">
  // Looks for the folder that releases are sent to, saved or not. Nothing is changed there.
  import { Button } from '$lib/components/ui/button'
  import { api } from '$lib/api'

  let { name, folder }: { name: string; folder: string } = $props()

  let busy = $state(false)
  let said = $state<{ text: string; failed: boolean; about: string } | null>(null)
  // an answer is about what was typed then
  const shown = $derived(said?.about === folder ? said : null)

  async function test() {
    const asked = folder
    busy = true
    said = null
    try {
      said = { text: (await api.testSendFolder(name, asked)).found, failed: false, about: asked }
    } catch (err) {
      said = { text: err instanceof Error ? err.message : String(err), failed: true, about: asked }
    } finally {
      busy = false
    }
  }
</script>

{#if folder.trim()}
  <div class="flex flex-wrap items-center gap-3">
    <Button variant="outline" size="sm" disabled={busy} onclick={test}>
      {busy ? 'Testing…' : 'Test the folder releases are sent to'}
    </Button>
    <p
      class={['min-w-0 text-sm wrap-anywhere', shown?.failed ? 'text-destructive' : 'text-muted-foreground']}
      role="status"
    >
      {shown?.text ?? ''}
    </p>
  </div>
{/if}
