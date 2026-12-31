<script lang="ts">
  // Where it goes, and whether each gets the right thing: a row for each tracker, more of them, and what is the same
  // for all.
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import PlusIcon from '@lucide/svelte/icons/plus'
  import XIcon from '@lucide/svelte/icons/x'
  import type { Release } from '$lib/release.svelte'
  import { router } from '$lib/router.svelte'
  import Fold from './Fold.svelte'
  import Section from './Section.svelte'
  import TrackerRow from './TrackerRow.svelte'

  let { release }: { release: Release } = $props()

  const at = $derived(release.parts.trackers)
  const asked = $derived(release.asked)
  const rows = $derived(release.rows)
  const unchecked = $derived(asked.filter((t) => !rows.some((row) => row.code === t.code)))
  const unsuited = $derived(new Map((at.details.unsuited ?? []).map((one) => [one.code, one.reason])))
  let all = $state(false)
  // a release that is out already does not go there again
  const settled = $derived([...(release.view.archive?.uploaded ?? []), ...(release.view.archive?.uncertain ?? [])])
  const free = $derived(release.trackers.filter((t) => !asked.includes(t) && !settled.includes(t.key)))
  const others = $derived(free.filter((t) => all || t.credentials === 'set'))
  const hidden = $derived(free.filter((t) => t.credentials !== 'set').length)

  const odd = $derived(release.toCheck.trackers)
  const warning = $derived(!odd ? '' : odd === 1 ? 'Look at 1 tracker' : `Look at ${odd} trackers`)

  const setTrackers = (codes: string[]) => void release.change({ trackers: codes })
  const codes = $derived(asked.map((t) => t.code))
  const clients = $derived(release.options?.clients ?? [])
  const location = $derived(release.parts.review.details.save_path)
  const send = $derived(release.parts.review.details.send)
  const lost = $derived(Boolean(location?.problem && !release.request.save_path && !release.request.no_inject))
  const options = $derived(
    [
      release.request.skip_dupe_check ? 'Does not look for dupes' : 'Looks for dupes',
      clients.length && (release.request.no_inject ? 'not added to a client' : `added to ${clients.join(', ')}`),
    ]
      .filter(Boolean)
      .join(', '),
  )
</script>

{#snippet takeOff(label: string, code: string)}
  <Button
    variant="ghost"
    size="icon-sm"
    title="Take it off this release"
    aria-label="Take {label} off this release"
    onclick={() => setTrackers(codes.filter((one) => one !== code))}
  >
    <XIcon />
  </Button>
{/snippet}

<Section id="trackers" title="Trackers" {warning}>
  {#if release.view.archive && !asked.length}<p class="p-4">Pick the trackers to send it to.</p>{/if}

  {#if asked.length || rows.length}
    <ul class="divide-y" aria-label="Goes to">
      {#each rows as row (row.name)}
        <TrackerRow {release} {row} only={asked.length === 1}>
          {#snippet actions()}{@render takeOff(row.label, row.code)}{/snippet}
        </TrackerRow>
      {/each}
      {#each unchecked as tracker (tracker.code)}
        {const reason = $derived(unsuited.get(tracker.code))}
        <li class="flex items-center gap-2 px-4 py-2">
          <div class="min-w-0 flex-1">
            <span class={['font-medium', reason && 'text-muted-foreground']}>{tracker.name}</span>
            {#if reason}<p class="text-sm text-muted-foreground wrap-anywhere">{reason}</p>{/if}
          </div>
          <span class="text-xs text-muted-foreground">{reason ? 'left out' : 'Not checked yet'}</span>
          {@render takeOff(tracker.name, tracker.code)}
        </li>
      {/each}
    </ul>
  {/if}

  {#if !rows.length && at.state === 'error' && release.options}
    <!-- one without a template stops the check, so it can be given one here too -->
    {#each asked.filter((t) => !t.nfo_template) as tracker (tracker.code)}
      <p class="p-4 text-muted-foreground">
        {tracker.name} has no NFO template.
        <a class="text-primary underline" href={router.href('settings', 'tracker')}>Give it one in Settings</a>
      </p>
    {/each}
  {/if}

  {#if others.length || hidden}
    <div class="space-y-2 px-4 py-3" role="group" aria-labelledby="add-tracker">
      <div class="flex min-h-7 flex-wrap items-center justify-between gap-2">
        <h4 id="add-tracker" class="font-medium">Add a tracker</h4>
        {#if hidden}
          <Button size="sm" variant="ghost" aria-expanded={all} onclick={() => (all = !all)}>
            {all ? 'Hide the ones not set up' : `Show ${hidden} ${hidden === 1 ? 'tracker' : 'trackers'} not set up`}
          </Button>
        {/if}
      </div>
      {#if others.length}
        <div class="grid grid-cols-[repeat(auto-fill,minmax(min(100%,14rem),1fr))] gap-2">
          {#each others as tracker (tracker.code)}
            <Button
              variant="outline"
              class="min-w-0 justify-start"
              onclick={() => setTrackers([...codes, tracker.code])}
            >
              <PlusIcon />
              <span class="min-w-0 flex-1 truncate text-left">{tracker.name}</span>
              {#if tracker.credentials !== 'set'}
                <span class="text-xs font-normal text-muted-foreground">not set up</span>
              {/if}
            </Button>
          {/each}
        </div>
      {/if}
    </div>
  {/if}

  <Fold
    title="Upload options"
    summary={options}
    given={release.request.skip_dupe_check || release.request.no_inject || Boolean(release.request.save_path)}
    warning={send?.problem
      ? 'The release cannot be sent'
      : lost
        ? 'No folder for qBittorrent'
        : location?.warning
          ? '1 to check'
          : ''}
    attention={lost || Boolean(send?.problem)}
  >
    <div class="flex flex-wrap gap-x-6 gap-y-2">
      <label class="flex items-center gap-2">
        <input
          type="checkbox"
          class="size-4 accent-primary"
          checked={!release.request.skip_dupe_check}
          onchange={(e) => void release.change({ skip_dupe_check: !e.currentTarget.checked })}
        />
        <span>Look for dupes</span>
      </label>
      {#if clients.length}
        <label class="flex items-center gap-2">
          <input
            type="checkbox"
            class="size-4 accent-primary"
            checked={!release.request.no_inject}
            onchange={(e) => void release.change({ no_inject: !e.currentTarget.checked })}
          />
          <span>Add the torrent to {clients.join(', ')}</span>
        </label>
      {/if}
    </div>

    {#if send && !release.request.no_inject}
      {#if send.problem}
        <p class="text-destructive wrap-anywhere">{send.problem}</p>
      {:else}
        <p class="wrap-anywhere">
          The release is sent to <span class="font-mono">{send.folder}</span> before it is uploaded.
        </p>
      {/if}
    {/if}

    {#if location && !release.request.no_inject}
      <div class="max-w-xl space-y-1">
        <label for="save-path" class="text-sm font-medium">Where qBittorrent finds this release</label>
        <Input
          id="save-path"
          class="font-mono"
          spellcheck="false"
          placeholder={location.configured ?? "qBittorrent's own choice"}
          aria-describedby="save-path-help"
          value={release.request.save_path ?? ''}
          onchange={(e) => void release.change({ save_path: e.currentTarget.value.trim() || null })}
        />
        <p id="save-path-help" class="text-xs text-muted-foreground">
          The folder as qBittorrent sees it, for this release only. Empty uses the profile's.
        </p>
        {#if location.problem && !release.request.save_path}
          <p class="text-destructive wrap-anywhere">{location.problem}</p>
        {/if}
        {#if location.warning}<p class="text-warning wrap-anywhere">{location.warning}</p>{/if}
      </div>
    {/if}
  </Fold>
</Section>
