<script lang="ts">
  // An NFO beside another: the one the template made, or the one another tracker gets. Only what differs is shown.
  import { Button } from '$lib/components/ui/button'
  import { api, type DraftReviewed } from '$lib/api'
  import { diffLines, folded } from '$lib/diff'
  import { selectClass } from '$lib/form'
  import type { Release } from '$lib/release.svelte'
  import Modal from '../Modal.svelte'

  let {
    release,
    tracker,
    others,
    text,
    made,
    onclose,
  }: {
    release: Release
    tracker: DraftReviewed
    others: DraftReviewed[]
    /** The tracker's own NFO, as it is on the page. */
    text: string
    /** Before it was changed by hand. */
    made: string
    onclose: () => void
  } = $props()

  const MADE = ''
  // svelte-ignore state_referenced_locally (what it opens with)
  let against = $state(made !== text || !others.length ? MADE : others[0].name)
  let theirs = $state<string | null>(null)
  let error = $state('')

  $effect(() => {
    const name = against
    error = ''
    if (name === MADE) {
      theirs = made
      return
    }
    let current = true
    theirs = null
    api.draftNfo(release.profile, release.id, name).then(
      (nfo) => current && (theirs = nfo.nfo.replaceAll('\r\n', '\n')),
      (err) => current && (error = err instanceof Error ? err.message : String(err)),
    )
    return () => (current = false)
  })

  const lines = $derived(theirs === null ? [] : diffLines(theirs, text))
  const [gone, came] = $derived([
    lines.filter((line) => line.kind === '-').length,
    lines.filter((line) => line.kind === '+').length,
  ])
  const other = $derived(others.find((item) => item.name === against)?.label ?? 'the template')
  const count = (n: number) => `${n} ${n === 1 ? 'line' : 'lines'}`
</script>

<Modal title="Compare the NFO for {tracker.label}" class="w-[min(64rem,calc(100vw-2rem))]" {onclose}>
  <div class="flex min-h-0 flex-col gap-3 p-4 text-sm">
    <div class="flex flex-wrap items-center gap-2">
      <label for="compare-with" class="font-medium">With</label>
      <select id="compare-with" class={[selectClass, 'w-auto max-w-full']} bind:value={against}>
        <option value={MADE}>the one the template made</option>
        {#each others as item (item.name)}<option value={item.name}>the one for {item.label}</option>{/each}
      </select>
      <p class="text-muted-foreground" role="status">
        {#if error}<span class="text-destructive">{error}</span>
        {:else if theirs === null}Reading it…
        {:else if !gone && !came}They are the same.
        {:else}{count(came)} only in this one, {count(gone)} only in the other.{/if}
      </p>
    </div>
    {#if gone || came}
      <!-- it can scroll, so the keyboard has to reach it -->
      <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
      <div
        class="min-h-0 overflow-auto rounded-md border bg-background font-mono text-xs leading-5"
        role="region"
        aria-label="What differs"
        tabindex="0"
      >
        <div class="w-max min-w-full">
          {#each folded(lines) as line, at (at)}
            {#if !line}
              <div class="border-y bg-muted/50 px-3 text-muted-foreground first:border-t-0 last:border-b-0">
                the same in both
              </div>
            {:else}
              <div
                class={[
                  'flex gap-2 px-3 whitespace-pre',
                  line.kind === '+' && 'bg-success/15',
                  line.kind === '-' && 'bg-destructive/15',
                ]}
              >
                <span aria-hidden="true" class="w-2 shrink-0 select-none">{line.kind}</span>
                {#if line.kind !== ' '}
                  <span class="sr-only">{line.kind === '+' ? 'Only in this one:' : `Only from ${other}:`}</span>
                {/if}
                <span>{line.text || ' '}</span>
              </div>
            {/if}
          {/each}
        </div>
      </div>
    {/if}
    <div class="flex justify-end"><Button variant="outline" onclick={onclose}>Close</Button></div>
  </div>
</Modal>
