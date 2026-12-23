<script lang="ts">
  // Another source for one encode: another episode's (the two change places), or any file on the server.
  import { untrack } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { selectClass } from '$lib/form'
  import type { Pair } from '$lib/api'
  import type { Release } from '$lib/release.svelte'
  import PathInput from '../PathInput.svelte'

  let { release, pairs, pair, onclose }: { release: Release; pairs: Pair[]; pair: Pair; onclose: () => void } = $props()

  const id = $props.id()
  const fix = $derived(pair.fix!)
  const others = $derived(pairs.filter((other) => other.fix && other.fix.path !== fix.path))
  let other = $state('')
  let path = $state(untrack(() => fix.path))
  let busy = $state(false)
  let problem = $state('')

  async function use(answers: Record<string, string | null>) {
    busy = true
    problem = ''
    try {
      await release.answers(answers)
      onclose()
    } catch (err) {
      problem = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }

  function swap() {
    const theirs = others.find((item) => item.fix!.id === other)?.fix
    if (theirs) void use({ [fix.id]: theirs.path, [theirs.id]: fix.path })
  }
</script>

<!-- not a form: it is drawn inside the question's own -->
<div class="space-y-3 rounded-md border bg-background p-3" role="group" aria-label="Another source for {pair.encode}">
  {#if others.length}
    <div class="space-y-1">
      <label for="{id}-other" class="text-sm font-medium">Swap with another episode's source</label>
      <div class="flex gap-2">
        <select id="{id}-other" class={[selectClass, 'min-w-0']} bind:value={other}>
          <option value="">Choose…</option>
          {#each others as item (item.fix!.id)}
            <option value={item.fix!.id}>{item.title ? `${item.title}: ` : ''}{item.source}</option>
          {/each}
        </select>
        <Button type="button" variant="outline" disabled={busy || !other} onclick={swap}>Swap</Button>
      </div>
    </div>
  {/if}
  <div class="space-y-1">
    <label for="{id}-path" class="text-sm font-medium">{others.length ? 'Or use this file' : 'Use this file'}</label>
    <PathInput id="{id}-path" pick="file" bind:value={path} />
  </div>
  {#if problem}<p class="text-sm text-destructive" role="alert">{problem}</p>{/if}
  <div class="flex flex-wrap gap-2">
    <Button
      type="button"
      size="sm"
      disabled={busy || !path.trim() || path.trim() === fix.path}
      onclick={() => use({ [fix.id]: path.trim() })}
    >
      Use this source
    </Button>
    {#if fix.given}
      <Button type="button" size="sm" variant="outline" disabled={busy} onclick={() => use({ [fix.id]: null })}>
        Back to the one that was found
      </Button>
    {/if}
    <Button type="button" size="sm" variant="ghost" onclick={onclose}>Cancel</Button>
  </div>
  <p class="text-xs text-muted-foreground">The files are read and checked again. Nothing is moved until you say so.</p>
</div>
