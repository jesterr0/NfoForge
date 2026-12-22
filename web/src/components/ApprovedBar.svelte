<script lang="ts">
  // The releases approved on their own pages, uploaded one after the other from here.
  import CloudUploadIcon from '@lucide/svelte/icons/cloud-upload'
  import { Button } from '$lib/components/ui/button'
  import { api, type DraftRow } from '$lib/api'
  import { runs } from '$lib/runs.svelte'

  let { profile, drafts, reload }: { profile: string; drafts: DraftRow[]; reload: (quiet?: boolean) => void } = $props()

  const queued = $derived(drafts.filter((draft) => draft.queued).length)
  const going = $derived(drafts.some((draft) => draft.state === 'uploading' && draft.approved_at))
  const approved = $derived(
    drafts.filter((draft) => draft.approved_at && !draft.queued && draft.state !== 'uploading').length,
  )
  const many = (n: number) => `${n} approved ${n === 1 ? 'release' : 'releases'}`

  let error = $state('')
  async function act(call: () => Promise<unknown>) {
    error = ''
    try {
      await call()
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    }
    void runs.refresh()
    reload(true)
  }

  // they leave the list one by one as they go out
  const moving = $derived(queued > 0 || runs.current !== null)
  $effect(() => {
    if (!moving) return
    const timer = setInterval(() => reload(true), 2000)
    return () => {
      clearInterval(timer)
      reload(true) // the last one has just ended
    }
  })
</script>

{#if queued || approved || going}
  <div class="mb-4 flex flex-wrap items-center gap-3 rounded-lg border bg-card p-4">
    <p class="min-w-0 flex-1 basis-60" role="status">
      {#if queued || going}
        Uploading the approved releases{queued ? `, ${queued} more to go` : ', this is the last one'}.
      {:else}
        {many(approved)} ready to go. They upload one after the other; one with a new possible dupe is left for you.
      {/if}
    </p>
    {#if queued}
      <Button variant="outline" onclick={() => act(() => api.stopApproved(profile))}>Stop after this one</Button>
    {:else if !going}
      <Button onclick={() => act(() => api.uploadApproved(profile))}><CloudUploadIcon />Upload approved</Button>
    {/if}
    {#if error}<p class="w-full text-destructive" role="alert">{error}</p>{/if}
  </div>
{/if}
