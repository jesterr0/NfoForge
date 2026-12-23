<script lang="ts">
  // Ends a run at once, after asking whether that is meant: it cannot be carried on from where it was.
  import { Button } from '$lib/components/ui/button'
  import { api } from '$lib/api'
  import Modal from './Modal.svelte'

  let { id, cancelled }: { id: string; cancelled: boolean } = $props()

  let confirming = $state(false)
  let sending = $state(false)
  let error = $state('')
  const cancelling = $derived(sending || cancelled)

  async function cancel() {
    confirming = false
    sending = true
    error = ''
    try {
      await api.cancel(id)
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      sending = false
    }
  }
</script>

<Button variant="destructive" disabled={cancelling} onclick={() => (confirming = true)}>
  {cancelling ? 'Cancelling…' : 'Cancel now'}
</Button>
{#if error}<p class="basis-full text-destructive wrap-anywhere" role="alert">{error}</p>{/if}

{#if confirming}
  <Modal title="Cancel this upload?" onclose={() => (confirming = false)}>
    <p class="p-4">
      What it is doing is ended at once, and nothing more is sent. What a tracker was sent already cannot be taken back.
      The upload goes on until you confirm.
    </p>
    <div class="flex justify-end gap-2 border-t p-4">
      <Button variant="outline" onclick={() => (confirming = false)}>Keep uploading</Button>
      <Button variant="destructive" onclick={cancel}>Cancel the upload</Button>
    </div>
  </Modal>
{/if}
