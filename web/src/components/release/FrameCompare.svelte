<script lang="ts">
  // The same moment of an encode and its source, side by side: another episode's source shows at once, also when its
  // length is right. Steps through the whole season.
  import { Button } from '$lib/components/ui/button'
  import { api, type Pair } from '$lib/api'
  import type { Release } from '$lib/release.svelte'
  import Modal from '../Modal.svelte'

  let {
    release,
    pairs,
    number = $bindable(),
    onclose,
  }: {
    release: Release
    pairs: Pair[]
    /** Which pair is shown, by its place in the list. */
    number: number
    onclose: () => void
  } = $props()

  const MOMENTS = [10, 30, 50, 70, 90]
  let at = $state(30)
  const pair = $derived(pairs[number])
  const usable = $derived(pairs.flatMap((item, i) => (item.frames ? [i] : [])))
  const place = $derived(usable.indexOf(number))

  type Shot = { url: string; error: string }
  let shots = $state<Record<'source' | 'encode', Shot>>({
    source: { url: '', error: '' },
    encode: { url: '', error: '' },
  })

  $effect(() => {
    const [which, moment] = [number, at]
    let gone = false
    const urls: string[] = []
    for (const side of ['source', 'encode'] as const) {
      shots[side] = { url: '', error: '' }
      api
        .pairFrame(release.profile, release.id, which, side, moment / 100)
        .then((picture) => {
          if (gone) return
          urls.push(URL.createObjectURL(picture))
          shots[side] = { url: urls.at(-1)!, error: '' }
        })
        .catch((err) => {
          if (!gone) shots[side] = { url: '', error: err instanceof Error ? err.message : String(err) }
        })
    }
    return () => {
      gone = true
      urls.forEach((url) => URL.revokeObjectURL(url))
    }
  })
</script>

<Modal title="Compare frames{pair?.title ? ` of ${pair.title}` : ''}" class="w-[min(90rem,calc(100vw-2rem))]" {onclose}>
  <div class="@container min-h-0 space-y-3 overflow-y-auto p-4 text-sm">
    <div class="flex flex-wrap items-center gap-2" role="group" aria-label="How far in">
      {#each MOMENTS as moment (moment)}
        <Button
          size="sm"
          variant={at === moment ? 'default' : 'outline'}
          aria-pressed={at === moment}
          onclick={() => (at = moment)}
        >
          {moment}%
        </Button>
      {/each}
      <span class="text-muted-foreground">of the way in</span>
    </div>
    {#if pair}
      <div class="grid gap-3 @2xl:grid-cols-2">
        {#each ['source', 'encode'] as const as side (side)}
          <figure class="min-w-0 space-y-1">
            <figcaption>
              <span class="font-medium">{side === 'source' ? 'Source' : 'Encode'}</span>
              <span class="block text-xs wrap-anywhere text-muted-foreground">{pair[side]}</span>
            </figcaption>
            <!-- as large as most pictures will be, so nothing jumps when it is there -->
            <div class="grid aspect-video w-full place-items-center overflow-hidden rounded-md border bg-black">
              {#if shots[side].url}
                <img src={shots[side].url} alt="{side} at {at}%" class="size-full object-contain" />
              {:else}
                <p role="status" class="p-4 text-center text-white">{shots[side].error || 'Reading the video…'}</p>
              {/if}
            </div>
          </figure>
        {/each}
      </div>
    {/if}
    <div class="flex flex-wrap items-center gap-2">
      {#if usable.length > 1}
        <Button variant="outline" disabled={place <= 0} onclick={() => (number = usable[place - 1])}>Previous</Button>
        <Button variant="outline" disabled={place >= usable.length - 1} onclick={() => (number = usable[place + 1])}>
          Next
        </Button>
        <span class="text-muted-foreground tabular-nums">{place + 1} of {usable.length}</span>
      {/if}
      <Button class="ml-auto" variant="outline" onclick={onclose}>Close</Button>
    </div>
  </div>
</Modal>
