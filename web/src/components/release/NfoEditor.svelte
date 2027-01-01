<script lang="ts">
  // The NFO one tracker is sent: read from the server, changed by hand, compared and taken back. With `preview` it is
  // first shown as the tracker's page will, and its text is one press away.
  import { onDestroy } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { api, type DraftNfo, type DraftReviewed } from '$lib/api'
  import { textClass } from '$lib/form'
  import type { Release } from '$lib/release.svelte'
  import NfoPreview from '../NfoPreview.svelte'
  import NfoCompare from './NfoCompare.svelte'

  let {
    release,
    sent,
    open = true,
    preview = false,
  }: {
    release: Release
    sent: DraftReviewed
    /** It is read once it can be seen. */
    open?: boolean
    preview?: boolean
  } = $props()

  const uid = $props.id()
  const at = $derived(release.parts.review)
  const others = $derived(release.reviewed.filter((item) => item.name !== sent.name))

  let nfo = $state.raw<DraftNfo | null>(null)
  let typed = $state<string | null>(null)
  let error = $state('')
  let comparing = $state(false)
  let drawn = $state(true)
  const lines = (text: string) => text.replaceAll('\r\n', '\n')
  const text = $derived(typed ?? lines(nfo?.nfo ?? ''))

  // read again each time the review was made again
  $effect(() => {
    if (at.state !== 'ready' || !sent || !open) return
    let current = true
    api.draftNfo(release.profile, release.id, sent.name).then(
      (found) => {
        if (!current) return
        nfo = found
        error = ''
      },
      (err) => {
        if (current) error = err instanceof Error ? err.message : String(err)
      },
    )
    return () => (current = false)
  })

  const key = $derived(`nfo ${sent.name} ${uid}`)
  function type(value: string | null) {
    typed = value
    release.typing[key] = value !== null
  }
  onDestroy(() => delete release.typing[key])

  async function send(value: string | null) {
    const taken = await release.editNfo(sent.name, value)
    if (!taken) return
    nfo = taken
    if (value === null || typed === value) type(null)
  }

  /** The screenshots and graphs by what the stand-in links to them are called. */
  const pictures = $derived.by(() => {
    const shots = release.parts.screenshots.details
    const file = (kind: 'picked' | 'graphs', name: string, made: number) =>
      api.draftFile(release.profile, release.id, kind, name, made)
    // they are numbered in the order of their names
    const names = [...(shots.images ?? [])].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0))
    return Object.fromEntries([
      ...names.map((name, i) => [String(i + 1), file('picked', name, shots.made ?? 0)]),
      ...(at.details.graphs ?? []).map((graph) => [graph.file.replace(/\.\w+$/, ''), file('graphs', graph.file, 0)]),
    ])
  })
</script>

{#if error}<p class="text-destructive" role="alert">{error}</p>{/if}
{#if nfo}
  <div class="space-y-1.5">
    <div class="flex min-h-7 flex-wrap items-center gap-2">
      <label for="{uid}-nfo" class="text-sm font-medium">
        NFO<span class="sr-only"> for {sent.label}</span>
      </label>
      {#if preview}
        <div class="flex rounded-lg border p-0.5" role="group" aria-label="Show the NFO as">
          <Button size="sm" variant={drawn ? 'secondary' : 'ghost'} aria-pressed={drawn} onclick={() => (drawn = true)}>
            Preview
          </Button>
          <Button
            size="sm"
            variant={drawn ? 'ghost' : 'secondary'}
            aria-pressed={!drawn}
            onclick={() => (drawn = false)}
          >
            Text
          </Button>
        </div>
      {/if}
      {#if nfo.edited || typed !== null}
        <Button variant="ghost" size="sm" onclick={() => send(null)}>Undo my changes</Button>
      {/if}
      {#if nfo.edited || typed !== null || others.length}
        <Button variant="ghost" size="sm" onclick={() => (comparing = true)}>Compare</Button>
      {/if}
    </div>
    {#if nfo.outdated}
      <div class="flex flex-wrap items-center gap-2 rounded-md border border-warning/60 p-3">
        <p class="min-w-0 flex-1 text-warning">
          The release changed after you edited this NFO, so parts of it may be wrong now.
        </p>
        <Button size="sm" variant="outline" onclick={() => send(null)}>Use the new NFO</Button>
        <Button size="sm" variant="outline" onclick={() => send(nfo!.nfo)}>Keep mine</Button>
      </div>
    {/if}
    {#if preview && drawn}
      <NfoPreview {text} {pictures} label="NFO for {sent.label}, as a page" />
    {:else}
      <textarea
        id="{uid}-nfo"
        class={[textClass, 'max-h-[32rem] min-h-40 text-xs']}
        rows="12"
        spellcheck="false"
        value={text}
        oninput={(e) => type(e.currentTarget.value)}
        onchange={(e) => void send(e.currentTarget.value)}></textarea>
      {#if text.includes('nfoforge.invalid')}
        <p class="text-xs text-muted-foreground">
          Links to nfoforge.invalid stand in for the screenshots. They become the real ones once those are uploaded.
        </p>
      {/if}
    {/if}
  </div>
{/if}

{#if nfo && comparing}
  <NfoCompare {release} tracker={sent} {others} {text} made={lines(nfo.made)} onclose={() => (comparing = false)} />
{/if}
