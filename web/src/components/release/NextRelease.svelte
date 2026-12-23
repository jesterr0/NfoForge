<script lang="ts">
  // The way to the next release that waits, so a few can be looked at one after the other: the next one down the list
  // of Releases, and after the last the first again. Nothing when there is none.
  import ArrowRightIcon from '@lucide/svelte/icons/arrow-right'
  import { Button } from '$lib/components/ui/button'
  import { api, type DraftRow } from '$lib/api'
  import { router } from '$lib/router.svelte'

  let {
    profile,
    id,
    again = '',
    found = $bindable(false),
    button = false,
  }: {
    profile: string
    /** The one that is open. */
    id: string
    /** Looked up again when this changes. */
    again?: string
    /** There is one. */
    found?: boolean
    button?: boolean
  } = $props()

  let next = $state.raw<DraftRow | null>(null)
  $effect(() => {
    void again
    const open = id
    let current = true
    api.drafts(profile).then(
      (drafts) => {
        if (!current) return
        const at = drafts.findIndex((draft) => draft.id === open)
        next =
          [...drafts.slice(at + 1), ...drafts.slice(0, Math.max(at, 0))].find(
            (draft) => draft.id !== open && !draft.approved_at && !draft.queued && draft.state !== 'uploading',
          ) ?? null
        found = next !== null
      },
      () => {}, // it is only a shortcut; the list is still there
    )
    return () => (current = false)
  })
  const name = $derived(next ? next.summary.input_name || next.name : '')
</script>

{#if next}
  {#if button}
    <Button
      href={router.href('releases', next.id)}
      class="max-w-full shrink"
      title={name}
      aria-keyshortcuts="N"
      data-key="next"
    >
      <span class="truncate">Next release<span class="sr-only">: {name}</span></span><ArrowRightIcon />
    </Button>
  {:else}
    <a
      href={router.href('releases', next.id)}
      class="inline-flex items-center gap-1 text-muted-foreground hover:text-foreground"
      title={name}
      aria-keyshortcuts="N"
      data-key="next"
    >
      Next release<span class="sr-only">: {name}</span>
      <ArrowRightIcon class="size-4" />
    </a>
  {/if}
{/if}
