<script lang="ts">
  // What a part asks, or what went wrong with it, at the top of its card.
  import RefreshCwIcon from '@lucide/svelte/icons/refresh-cw'
  import { Button } from '$lib/components/ui/button'
  import type { PartName } from '$lib/api'
  import type { Release } from '$lib/release.svelte'
  import QuestionForm from '../QuestionForm.svelte'

  let {
    release,
    part,
    asks = true,
  }: {
    release: Release
    part: PartName
    /** Show its question here; a card that has a place of its own for the answer does not. */
    asks?: boolean
  } = $props()

  const at = $derived(release.parts[part])
</script>

{#if at.problem}
  <div class="flex flex-wrap items-start gap-3 rounded-md border border-destructive/40 bg-destructive/5 p-3">
    <p class="min-w-0 flex-1 wrap-anywhere whitespace-pre-wrap text-destructive">{at.problem}</p>
    {#if at.state === 'error'}
      <Button size="sm" variant="outline" disabled={release.saving > 0} onclick={() => release.redo(part)}>
        <RefreshCwIcon />Try again
      </Button>
    {/if}
  </div>
{/if}
{#if at.question && asks}
  {#key at.question.id}
    <QuestionForm
      question={at.question}
      {release}
      hints={false}
      onanswer={(value) => release.answer(at.question!.id, value)}
    />
  {/key}
{/if}
