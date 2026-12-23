<script lang="ts">
  // What each tracker is about to be sent, a tab per tracker: its title, NFO, screenshots and possible dupes. The answer
  // is the trackers left ticked and the NFOs that were changed. Links in an NFO to screenshots that are not uploaded yet
  // are stand-ins; the server puts the real ones in their place.
  import { untrack } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import type { Question, ReviewAnswer } from '$lib/api'
  import DupeList from './DupeList.svelte'
  import RenameList from './RenameList.svelte'
  import ShotStrip from './ShotStrip.svelte'
  import Tabs from './Tabs.svelte'

  let { question, answer = $bindable() }: { question: Question; answer: ReviewAnswer } = $props()

  const trackers = $derived(question.trackers ?? [])
  const shots = $derived(question.screenshots ?? [])
  const renames = $derived(question.renames ?? [])
  let open = $state(untrack(() => question.trackers?.[0]?.name ?? ''))

  const lines = (text: string) => text.replaceAll('\r\n', '\n')
  function edit(name: string, shown: string, text: string) {
    if (text === lines(shown)) delete answer.nfos[name]
    else answer.nfos[name] = text
  }
</script>

<div class="space-y-4">
  {#if renames.length}
    <div class="rounded-md border p-3 text-sm">
      <p class="font-medium" id="review-renames">Renamed when you upload</p>
      <div class="mt-2"><RenameList {renames} labelledby="review-renames" /></div>
    </div>
  {/if}
  <Tabs items={trackers} bind:value={open} label="Trackers" prefix="review">
    {#snippet tab(item)}
      <span class={{ 'line-through': !answer.trackers.includes(item.name) }}>{item.label}</span>
      {#if !answer.trackers.includes(item.name)}<span class="ml-1 text-xs">left out</span>{/if}
      {#if item.name in answer.nfos}<span class="ml-1 text-xs text-primary">edited</span>{/if}
    {/snippet}
  </Tabs>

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
            {#if item.dupes.length}<div class="mt-2"><DupeList dupes={item.dupes} /></div>{/if}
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
          {#if item.screenshots && shots.length}<ShotStrip {shots} />{/if}
        </div>
      </div>
    </div>
  {/each}
</div>
