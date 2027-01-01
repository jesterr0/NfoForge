<script lang="ts">
  // The Upload button of a draft in the list: opens the same last look as the release's own page.
  import CloudUploadIcon from '@lucide/svelte/icons/cloud-upload'
  import { onDestroy } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { api } from '$lib/api'
  import { Release } from '$lib/release.svelte'
  import { router } from '$lib/router.svelte'
  import { runs } from '$lib/runs.svelte'
  import Modal from './Modal.svelte'
  import FinalCheck from './release/FinalCheck.svelte'

  let { profile, id, name }: { profile: string; id: string; name: string } = $props()

  let open = $state(false)
  let release = $state.raw<Release | null>(null)
  let error = $state('')

  function close() {
    open = false
    release?.close()
    release = null
  }
  onDestroy(close)

  async function start() {
    error = ''
    open = true
    try {
      const view = await api.draft(profile, id)
      if (open) release = new Release(profile, view, close)
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    }
  }

  function done() {
    void runs.refresh()
    close()
    router.go('releases', id)
  }
</script>

<Button size="sm" variant="outline" aria-label="Upload {name}" onclick={start}><CloudUploadIcon />Upload</Button>

{#if open && release}
  <FinalCheck {release} page={router.href('releases', id)} onclose={close} ondone={done} />
{:else if open}
  <Modal title="Check before upload" onclose={close}>
    <div class="space-y-4 p-4">
      {#if error}<p class="text-destructive wrap-anywhere" role="alert">{error}</p>
      {:else}<p class="text-muted-foreground" role="status">Reading it…</p>{/if}
      <div class="flex justify-end"><Button variant="ghost" onclick={close}>Back</Button></div>
    </div>
  </Modal>
{/if}
