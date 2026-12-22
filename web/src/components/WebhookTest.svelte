<script lang="ts">
  // Sends a message to the profile's webhook, as it is saved.
  import { Button } from '$lib/components/ui/button'
  import { api } from '$lib/api'

  let { name, set, unsaved }: { name: string; set: boolean; unsaved: boolean } = $props()

  let busy = $state(false)
  let said = $state('')
  let failed = $state(false)

  async function send() {
    busy = true
    said = ''
    try {
      await api.testWebhook(name)
      failed = false
      said = 'Sent. It should be there now.'
    } catch (err) {
      failed = true
      said = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }
</script>

{#if set || unsaved}
  <div class="flex flex-wrap items-center gap-3">
    <Button variant="outline" size="sm" disabled={busy || unsaved} onclick={send}>
      {busy ? 'Sending…' : 'Send a test notification'}
    </Button>
    <p class={['text-sm', failed ? 'text-destructive' : 'text-muted-foreground']} role="status">
      {unsaved ? 'Save the webhook to test it.' : said}
    </p>
  </div>
{/if}
