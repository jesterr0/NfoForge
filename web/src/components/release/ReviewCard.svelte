<script lang="ts">
  // What each tracker is about to be sent, a tab per tracker. An NFO changed here is kept until it is undone, and says
  // so when the one made from the template has changed since.
  import { Button } from '$lib/components/ui/button'
  import { api, type DraftNfo, type DraftReviewed } from '$lib/api'
  import { textClass } from '$lib/form'
  import type { Release } from '$lib/release.svelte'
  import NfoCompare from './NfoCompare.svelte'
  import DupeList from '../DupeList.svelte'
  import ShotStrip from '../ShotStrip.svelte'
  import Tabs from '../Tabs.svelte'
  import PartCard from './PartCard.svelte'
  import PartProblem from './PartProblem.svelte'

  let { release }: { release: Release } = $props()

  const at = $derived(release.parts.review)
  const trackers = $derived(release.reviewed)
  const shots = $derived(
    (at.details.screenshots ?? []).map((name) => ({
      name,
      url: api.draftFile(release.profile, release.id, 'picked', name, release.parts.screenshots.details.made ?? 0),
    })),
  )

  const graphs = $derived(
    (at.details.graphs ?? []).map(({ file, label }) => ({
      name: label,
      url: api.draftFile(release.profile, release.id, 'graphs', file, 0),
    })),
  )

  let picked = $state('')
  const open = $derived(trackers.some((t) => t.name === picked) ? picked : (trackers[0]?.name ?? ''))

  let nfos = $state.raw<Record<string, DraftNfo>>({})
  let typed = $state<Record<string, string>>({})
  let error = $state('')
  let comparing = $state('')

  // read again each time the review was made again
  $effect(() => {
    const [review, tracker] = [at, open]
    if (review.state !== 'ready' || !tracker) return
    let current = true
    api.draftNfo(release.profile, release.id, tracker).then(
      (nfo) => {
        if (!current) return
        nfos = { ...nfos, [tracker]: nfo }
        error = ''
      },
      (err) => {
        if (current) error = err instanceof Error ? err.message : String(err)
      },
    )
    return () => (current = false)
  })

  function type(tracker: string, text: string | null) {
    if (text === null) delete typed[tracker]
    else typed[tracker] = text
    release.typing[`nfo ${tracker}`] = text !== null
  }

  async function send(tracker: string, text: string | null) {
    const nfo = await release.editNfo(tracker, text)
    if (!nfo) return
    nfos = { ...nfos, [tracker]: nfo }
    if (text === null || typed[tracker] === text) type(tracker, null)
  }

  const lines = (text: string) => text.replaceAll('\r\n', '\n')
  const outdated = $derived(trackers.filter((t) => t.outdated).length)
  const summary = $derived(
    trackers.length ? `${release.going.length} of ${trackers.length} to upload to` : 'Titles and NFOs',
  )
  const sends = (item: DraftReviewed) =>
    `${item.screenshots || 'none'}${item.image_host ? `, to ${item.image_host}` : ''}`
</script>

<PartCard
  title="Review"
  states={[at.state]}
  summary={release.going.length === trackers.length && trackers.length ? 'Titles and NFOs' : summary}
  warning={outdated ? 'An edited NFO is out of date' : ''}
  attention={trackers.length > 0}
>
  <PartProblem {release} part="review" />
  {#if error}<p class="text-destructive" role="alert">{error}</p>{/if}

  {#if !trackers.length && ['stale', 'working'].includes(at.state)}
    <p class="text-muted-foreground">Made once every part above is ready.</p>
  {/if}
  {#if trackers.length}
    <div inert={at.state !== 'ready'} class={{ 'opacity-60': at.state !== 'ready' }}>
      <Tabs items={trackers} bind:value={() => open, (name) => (picked = name)} label="Trackers" prefix="review">
        {#snippet tab(item)}
          <span class={{ 'line-through': !release.selected(item) }}>{item.label}</span>
          {#if !release.selected(item)}<span class="ml-1 text-xs">left out</span>{/if}
          {#if item.outdated}<span class="ml-1 text-xs text-warning">out of date</span>
          {:else if item.edited}<span class="ml-1 text-xs text-primary">edited</span>{/if}
        {/snippet}
      </Tabs>

      {#each trackers as item (item.name)}
        {const nfo = $derived(nfos[item.name])}
        <div role="tabpanel" aria-labelledby="review-{item.name}" hidden={open !== item.name}>
          <div class="space-y-4 pt-4">
            <label class="flex w-fit items-center gap-2 font-medium">
              <input
                type="checkbox"
                class="size-4 accent-primary"
                checked={release.selected(item)}
                onchange={(e) => release.select(item, e.currentTarget.checked)}
              />
              <span>Upload to {item.label}</span>
            </label>

            {#if item.problem}
              <div class="space-y-2 rounded-md border border-warning/60 p-3">
                <p class="font-medium text-warning wrap-anywhere">{item.problem}</p>
                {#if item.dupes.length}<DupeList dupes={item.dupes} />{/if}
              </div>
            {/if}

            <div>
              <p class="text-sm font-medium">Title</p>
              <p class="font-mono text-sm wrap-anywhere">{item.title || 'None: this tracker makes its own.'}</p>
            </div>

            {#if nfo}
              {const text = $derived(typed[item.name] ?? lines(nfo.nfo))}
              <div class="space-y-1.5">
                <div class="flex min-h-7 flex-wrap items-center gap-2">
                  <label for="nfo-{item.name}" class="text-sm font-medium">NFO</label>
                  {#if nfo.edited || item.name in typed}
                    <span class="text-xs text-primary">edited</span>
                    <Button variant="ghost" size="sm" onclick={() => send(item.name, null)}>Undo my changes</Button>
                  {/if}
                  {#if nfo.edited || item.name in typed || trackers.length > 1}
                    <Button variant="ghost" size="sm" onclick={() => (comparing = item.name)}>Compare</Button>
                  {/if}
                </div>
                {#if nfo.outdated}
                  <div class="flex flex-wrap items-center gap-2 rounded-md border border-warning/60 p-3">
                    <p class="min-w-0 flex-1 text-warning">
                      The release changed after you edited this NFO, so parts of it may be wrong now.
                    </p>
                    <Button size="sm" variant="outline" onclick={() => send(item.name, null)}>Use the new NFO</Button>
                    <Button size="sm" variant="outline" onclick={() => send(item.name, nfo.nfo)}>Keep mine</Button>
                  </div>
                {/if}
                <textarea
                  id="nfo-{item.name}"
                  class={[textClass, 'max-h-[32rem] min-h-40 text-xs']}
                  rows="12"
                  spellcheck="false"
                  value={text}
                  oninput={(e) => type(item.name, e.currentTarget.value)}
                  onchange={(e) => void send(item.name, e.currentTarget.value)}></textarea>
                {#if text.includes('nfoforge.invalid')}
                  <p class="text-xs text-muted-foreground">
                    Links to nfoforge.invalid stand in for the screenshots. They become the real ones once those are
                    uploaded.
                  </p>
                {/if}
              </div>
            {/if}

            {#if nfo && comparing === item.name}
              <NfoCompare
                {release}
                tracker={item}
                others={trackers.filter((other) => other.name !== item.name)}
                text={typed[item.name] ?? lines(nfo.nfo)}
                made={lines(nfo.made)}
                onclose={() => (comparing = '')}
              />
            {/if}

            <div class="space-y-1.5">
              <p class="text-sm font-medium">Screenshots: <span class="font-normal">{sends(item)}</span></p>
              {#if item.screenshots && shots.length}<ShotStrip {shots} />{/if}
            </div>
            {#if graphs.length || at.details.graph_problems?.length}
              <div class="space-y-1.5">
                <p class="text-sm font-medium">
                  Graphs: <span class="font-normal">in the NFOs whose template has their token</span>
                </p>
                {#if graphs.length}<ShotStrip shots={graphs} />{/if}
                {#each at.details.graph_problems ?? [] as problem (problem)}
                  <p class="text-sm text-warning wrap-anywhere">{problem}</p>
                {/each}
              </div>
            {/if}
          </div>
        </div>
      {/each}
    </div>
  {/if}
</PartCard>
