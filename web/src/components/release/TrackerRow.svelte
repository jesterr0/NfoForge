<script lang="ts">
  // One tracker, and all that is about it: whether it goes there, what it may have already, and what it is sent. Its
  // title is always seen, and its name stays in sight while what it is sent is read. An NFO changed here is kept until it is undone, and says so when the one made from the
  // template has changed since.
  import ChevronRightIcon from '@lucide/svelte/icons/chevron-right'
  import { onDestroy, type Snippet } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type DraftNfo, type DraftTracker } from '$lib/api'
  import { selectClass, textClass } from '$lib/form'
  import type { Release } from '$lib/release.svelte'
  import { router } from '$lib/router.svelte'
  import DupeList from '../DupeList.svelte'
  import ShotStrip from '../ShotStrip.svelte'
  import NfoCompare from './NfoCompare.svelte'

  let {
    release,
    row,
    only,
    actions,
  }: {
    release: Release
    row: DraftTracker
    /** It goes nowhere else, so there is no other to push out of sight: it is open. */
    only: boolean
    actions: Snippet
  } = $props()

  const uid = $props.id()
  const at = $derived(release.parts.review)
  /** What it is about to be sent, once that was made. */
  const sent = $derived(release.reviewed.find((item) => item.name === row.name))
  const others = $derived(release.reviewed.filter((item) => item.name !== row.name))
  const done = $derived(at.state === 'ready')

  const tracker = $derived(release.trackers.find((t) => t.code === row.code))
  const own = $derived(tracker?.nfo_template)
  const hosts = $derived(release.options?.image_hosts ?? [])
  const noHosts = $derived(hosts.every((host) => host === 'Disabled'))
  const hostless = $derived(release.homeless.some((t) => t.name === row.name))
  const shown = $derived(release.parts.screenshots.details.enabled !== false)
  /** The host it gets when none is picked here, as far as that is known. */
  function automatic(name: string): string {
    const now = at.details.hosts?.[name]
    if (release.request.tracker_hosts[name] || !now) return 'Automatic'
    return now === 'Disabled' ? 'None yet: pick one' : `${now} (automatic)`
  }

  let byHand = $state<boolean | null>(null)
  const open = $derived(byHand ?? (only || hostless || Boolean(sent?.outdated)))

  const template = $derived(release.request.tracker_templates[row.name] || own)
  const shots = $derived(
    !sent
      ? ''
      : !sent.screenshots
        ? 'no screenshots'
        : `${sent.screenshots} ${sent.screenshots === 1 ? 'screenshot' : 'screenshots'}${sent.image_host ? ` to ${sent.image_host}` : ''}`,
  )
  const summary = $derived([template && `${template} template`, shots].filter(Boolean).join(', '))

  const graphs = $derived(
    (at.details.graphs ?? []).map(({ file, label }) => ({
      name: label,
      url: api.draftFile(release.profile, release.id, 'graphs', file, 0),
    })),
  )

  let nfo = $state.raw<DraftNfo | null>(null)
  let typed = $state<string | null>(null)
  let error = $state('')
  let comparing = $state(false)
  const lines = (text: string) => text.replaceAll('\r\n', '\n')
  const text = $derived(typed ?? lines(nfo?.nfo ?? ''))

  // read again each time the review was made again
  $effect(() => {
    if (at.state !== 'ready' || !sent || !open) return
    let current = true
    api.draftNfo(release.profile, release.id, row.name).then(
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

  function type(value: string | null) {
    typed = value
    release.typing[`nfo ${row.name}`] = value !== null
  }
  onDestroy(() => delete release.typing[`nfo ${row.name}`])

  async function send(value: string | null) {
    const taken = await release.editNfo(row.name, value)
    if (!taken) return
    nfo = taken
    if (value === null || typed === value) type(null)
  }
</script>

<li>
  <div class={['tracker-name z-10 bg-card', open && 'sm:sticky']}>
    <div class="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2">
      {#if row.problem}
        <span class="min-w-0 flex-1 basis-32 font-medium">{row.label}</span>
      {:else}
        <label class="flex min-w-0 flex-1 basis-32 items-center gap-2 font-medium">
          <input
            type="checkbox"
            class="size-4 accent-primary"
            checked={release.selected(row)}
            onchange={(e) => release.select(row, e.currentTarget.checked)}
          />
          <span>{row.label}</span>
        </label>
      {/if}
      {#if !release.selected(row)}<span class="text-xs text-muted-foreground">left out</span>{/if}
      {#if !row.problem}
        <span class="text-xs text-muted-foreground">
          {release.parts.trackers.details.checked ? 'No dupes found' : 'Not checked for dupes'}
        </span>
      {/if}
      {#if release.selected(row)}
        <label class="flex items-center gap-2 text-sm" title="To upload it yourself. For this release only.">
          <input
            type="checkbox"
            class="size-4 accent-primary"
            checked={!release.uploads(row.name)}
            onchange={(e) => release.setUploads(row.name, !e.currentTarget.checked)}
          />
          <span>Only make the files<span class="sr-only"> for {row.label}</span></span>
        </label>
      {/if}
      {@render actions()}
    </div>
  </div>

  <div class="space-y-3 px-4 pb-4">
    {#if sent}
      <p class={['font-mono text-sm wrap-anywhere', !done && 'dimmed']}>
        <span class="sr-only">Title: </span>
        {#if sent.title}{sent.title}{:else}<span class="font-sans text-muted-foreground">
            This tracker makes its own title.
          </span>{/if}
      </p>
    {/if}
    {#if row.problem}
      <div class="space-y-2 rounded-md border border-warning/60 p-3">
        <p class="font-medium text-warning wrap-anywhere">{row.problem}</p>
        {#if row.dupes.length}<DupeList dupes={row.dupes} />{/if}
        <label class="flex w-fit items-center gap-2">
          <input
            type="checkbox"
            class="size-4 accent-primary"
            checked={release.selected(row)}
            onchange={(e) => release.select(row, e.currentTarget.checked)}
          />
          <span>Upload to {row.label} anyway</span>
        </label>
      </div>
    {/if}

    <div class="well rounded-md border">
      <button
        type="button"
        class="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left outline-none hover:bg-accent/50 focus-visible:ring-3 focus-visible:ring-ring/50"
        aria-expanded={open}
        aria-controls="{uid}-more"
        onclick={() => (byHand = !open)}
      >
        <ChevronRightIcon class={['size-4 shrink-0 transition-transform', open && 'rotate-90']} />
        <span class="shrink-0 font-medium">NFO and options<span class="sr-only"> of {row.label}</span></span>
        <span class="min-w-0 flex-1 truncate text-muted-foreground">{summary}</span>
        {#if sent?.outdated}<span class="shrink-0 text-xs font-medium text-warning">edited NFO out of date</span>
        {:else if hostless}<span class="shrink-0 text-xs font-medium text-warning">no image host</span>
        {:else if sent?.edited}<span class="shrink-0 text-xs text-primary">NFO edited</span>{/if}
      </button>
      <div id="{uid}-more" hidden={open ? false : 'until-found'} onbeforematch={() => (byHand = true)}>
        <!-- what the keyboard reaches in here stays out from under the name too -->
        <div class="space-y-4 border-t p-3 sm:**:scroll-mt-14" onfocusin={() => (byHand = true)}>
          <div class="grid gap-3 sm:grid-cols-2">
            {#if shown && hosts.length}
              <div>
                <label for="host-{row.name}" class="mb-1 block text-sm text-muted-foreground">Image host</label>
                <select
                  id="host-{row.name}"
                  class={[selectClass, hostless && 'border-warning']}
                  aria-describedby={hostless ? `host-${row.name}-help` : undefined}
                  value={release.request.tracker_hosts[row.name] ?? ''}
                  onchange={(e) => release.forTracker('tracker_hosts', row.name, e.currentTarget.value)}
                >
                  <option value="">{automatic(row.name)}</option>
                  {#each hosts as host (host)}
                    <option value={host}>{host === 'Disabled' ? 'None: send no screenshots' : host}</option>
                  {/each}
                </select>
                {#if hostless}
                  <p id="host-{row.name}-help" class="mt-1 text-sm text-warning">
                    {#if noHosts}
                      No image host is set up, so it gets no screenshots.
                      <a class="text-primary underline" href={router.href('settings', 'image_hosts')}>
                        Set one up in Settings
                      </a>
                    {:else}
                      It gets no screenshots until you pick a host. The one you pick is remembered for the next release.
                    {/if}
                  </p>
                {/if}
              </div>
            {/if}
            <div>
              <label for="template-{row.name}" class="mb-1 block text-sm text-muted-foreground">NFO template</label>
              <select
                id="template-{row.name}"
                class={selectClass}
                value={release.request.tracker_templates[row.name] ?? ''}
                onchange={(e) => release.forTracker('tracker_templates', row.name, e.currentTarget.value)}
              >
                <option value="">{own ? `${own} (the profile's)` : "The profile's"}</option>
                {#each release.options?.templates ?? [] as template (template)}
                  {#if template !== own}<option value={template}>{template}</option>{/if}
                {/each}
              </select>
            </div>
            {#if tracker?.fills_requests}
              <div>
                <label for="request-{row.name}" class="mb-1 block text-sm text-muted-foreground">
                  Request it fills (optional)
                </label>
                <Input
                  id="request-{row.name}"
                  autocomplete="off"
                  spellcheck="false"
                  aria-describedby="request-{row.name}-help"
                  value={release.request.tracker_requests[row.name] ?? ''}
                  onchange={(e) => release.forTracker('tracker_requests', row.name, e.currentTarget.value.trim())}
                />
                <p id="request-{row.name}-help" class="mt-1 text-sm text-muted-foreground">
                  The number of a request on {row.label}, or its page's address.
                </p>
              </div>
            {/if}
          </div>

          {#if error}<p class="text-destructive" role="alert">{error}</p>{/if}
          {#if sent}
            <div inert={!done} class={['space-y-4', !done && 'dimmed']}>
              {#if nfo}
                <div class="space-y-1.5">
                  <div class="flex min-h-7 flex-wrap items-center gap-2">
                    <label for="nfo-{row.name}" class="text-sm font-medium">
                      NFO<span class="sr-only"> for {row.label}</span>
                    </label>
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
                  <textarea
                    id="nfo-{row.name}"
                    class={[textClass, 'max-h-[32rem] min-h-40 text-xs']}
                    rows="12"
                    spellcheck="false"
                    value={text}
                    oninput={(e) => type(e.currentTarget.value)}
                    onchange={(e) => void send(e.currentTarget.value)}></textarea>
                  {#if text.includes('nfoforge.invalid')}
                    <p class="text-xs text-muted-foreground">
                      Links to nfoforge.invalid stand in for the screenshots. They become the real ones once those are
                      uploaded.
                    </p>
                  {/if}
                </div>
              {/if}

              {#if nfo && comparing}
                <NfoCompare
                  {release}
                  tracker={sent}
                  {others}
                  {text}
                  made={lines(nfo.made)}
                  onclose={() => (comparing = false)}
                />
              {/if}

              <p class="text-sm">
                <span class="font-medium">Screenshots:</span>
                {sent.screenshots || 'none'}{sent.image_host ? `, to ${sent.image_host}` : ''}
              </p>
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
          {/if}
        </div>
      </div>
    </div>
  </div>
</li>
