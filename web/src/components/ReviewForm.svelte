<script lang="ts">
  // What each tracker is about to be sent, a tab per tracker: its title, NFO, screenshots and possible dupes. The answer
  // is the trackers left ticked and the NFOs that were changed. Links in an NFO to screenshots that are not uploaded yet
  // are stand-ins; the server puts the real ones in their place.
  import { untrack } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import type { Question, ReviewAnswer } from '$lib/api'

  let { question, answer = $bindable() }: { question: Question; answer: ReviewAnswer } = $props()

  const trackers = $derived(question.trackers ?? [])
  const shots = $derived(question.screenshots ?? [])
  const renames = $derived(question.renames ?? [])
  let open = $state(untrack(() => question.trackers?.[0]?.name ?? ''))
  let tablist = $state<HTMLElement>()

  function select(name: string) {
    open = name
    document.getElementById(`review-${name}`)?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }

  function onkeydown(e: KeyboardEvent) {
    const at = trackers.findIndex((t) => t.name === open)
    const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: trackers.length - 1 }[e.key]
    if (to === undefined) return
    e.preventDefault()
    const next = (to + trackers.length) % trackers.length
    select(trackers[next].name)
    ;(tablist?.children[next] as HTMLElement | undefined)?.focus()
  }

  const lines = (text: string) => text.replaceAll('\r\n', '\n')
  function edit(name: string, shown: string, text: string) {
    if (text === lines(shown)) delete answer.nfos[name]
    else answer.nfos[name] = text
  }
  // only a real page: the address comes from a tracker's reply
  const web = (url: string) => /^https?:\/\//i.test(url)
</script>

<div class="space-y-4">
  {#if renames.length}
    <div class="rounded-md border p-3 text-sm">
      <p class="font-medium" id="review-renames">Renamed when you upload</p>
      <!-- svelte-ignore a11y_no_noninteractive_tabindex (a long list scrolls, so it has to be reachable) -->
      <ul class="mt-2 max-h-48 space-y-2 overflow-y-auto" aria-labelledby="review-renames" tabindex="0">
        {#each renames as item, i (i)}
          <li class="font-mono text-xs wrap-anywhere">
            <span class="text-muted-foreground">{item.from}</span>
            <span aria-hidden="true">→</span><span class="sr-only">becomes</span>
            {item.to}
          </li>
        {/each}
      </ul>
    </div>
  {/if}
  <div
    bind:this={tablist}
    class="flex overflow-x-auto border-b [scrollbar-width:none]"
    role="tablist"
    aria-label="Trackers"
    tabindex="-1"
    {onkeydown}
  >
    {#each trackers as item (item.name)}
      <button
        type="button"
        role="tab"
        id="review-{item.name}"
        class="relative flex-none px-3 py-2 text-muted-foreground hover:text-foreground aria-selected:text-foreground aria-selected:after:absolute aria-selected:after:inset-x-0 aria-selected:after:bottom-0 aria-selected:after:border-b-2 aria-selected:after:border-primary"
        aria-selected={open === item.name}
        tabindex={open === item.name ? 0 : -1}
        onclick={() => select(item.name)}
      >
        <span class={{ 'line-through': !answer.trackers.includes(item.name) }}>{item.label}</span>
        {#if !answer.trackers.includes(item.name)}<span class="ml-1 text-xs">left out</span>{/if}
        {#if item.name in answer.nfos}<span class="ml-1 text-xs text-primary">edited</span>{/if}
      </button>
    {/each}
  </div>

  {#each trackers as item (item.name)}
    <div role="tabpanel" aria-labelledby="review-{item.name}" hidden={open !== item.name}>
      <div class="space-y-4 pt-4">
        <label class="flex items-center gap-2 font-medium">
          <input type="checkbox" class="size-4 accent-primary" value={item.name} bind:group={answer.trackers} />
          <span>Upload to {item.label}</span>
        </label>

        {#if item.problem}
          <div class="rounded-md border border-warning/60 p-3">
            <p class="font-medium text-warning wrap-anywhere">{item.problem}</p>
            {#if item.dupes.length}
              <ul class="mt-2 max-h-48 space-y-1 overflow-y-auto text-sm">
                {#each item.dupes as dupe, i (i)}
                  <li class="wrap-anywhere">
                    {#if web(dupe.url)}
                      <a class="text-primary hover:underline" href={dupe.url} target="_blank" rel="noopener noreferrer">
                        {dupe.name}
                      </a>
                    {:else}{dupe.name}{/if}
                  </li>
                {/each}
              </ul>
            {/if}
          </div>
        {/if}

        <div>
          <p class="text-sm font-medium">Title</p>
          <p class="font-mono text-sm wrap-anywhere">{item.title || 'None: this tracker makes its own.'}</p>
        </div>

        <div class="space-y-1.5">
          <div class="flex items-center gap-3">
            <label for="nfo-{item.name}" class="text-sm font-medium">NFO</label>
            {#if item.name in answer.nfos}
              <Button type="button" variant="ghost" size="sm" onclick={() => delete answer.nfos[item.name]}>
                Undo my changes
              </Button>
            {/if}
          </div>
          <textarea
            id="nfo-{item.name}"
            class="field-sizing-content block max-h-[32rem] min-h-40 w-full rounded-md border border-input bg-transparent px-2.5 py-1.5 font-mono text-xs dark:bg-input/30"
            rows="12"
            spellcheck="false"
            value={answer.nfos[item.name] ?? lines(item.nfo)}
            oninput={(e) => edit(item.name, item.nfo, e.currentTarget.value)}></textarea>
          {#if (answer.nfos[item.name] ?? item.nfo).includes('nfoforge.invalid')}
            <p class="text-xs text-muted-foreground">
              Links to nfoforge.invalid stand in for the screenshots. They become the real ones once those are uploaded.
            </p>
          {/if}
        </div>

        <div class="space-y-1.5">
          <p class="text-sm font-medium">
            Screenshots:
            <span class="font-normal">
              {item.screenshots || 'none'}{item.image_host ? `, to ${item.image_host}` : ''}
            </span>
          </p>
          {#if item.screenshots && shots.length}
            <ol class="flex gap-2 overflow-x-auto pb-2">
              {#each shots as shot (shot.url)}
                <li class="flex-none">
                  <a href={shot.url} target="_blank" rel="noopener" title={shot.name}>
                    <img src={shot.url} alt={shot.name} loading="lazy" class="h-24 w-auto min-w-24 rounded" />
                  </a>
                </li>
              {/each}
            </ol>
          {/if}
        </div>
      </div>
    </div>
  {/each}
</div>
