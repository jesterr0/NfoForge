<script lang="ts">
  // Where it goes: each tracker with what it may already have, its image host and its NFO template.
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import XIcon from '@lucide/svelte/icons/x'
  import { selectClass } from '$lib/form'
  import type { Release } from '$lib/release.svelte'
  import { router } from '$lib/router.svelte'
  import DupeList from '../DupeList.svelte'
  import PartCard from './PartCard.svelte'
  import PartProblem from './PartProblem.svelte'

  let { release }: { release: Release } = $props()

  const at = $derived(release.parts.trackers)
  const rows = $derived(at.details.trackers ?? [])
  const named = (code: string) => release.trackers.find((t) => t.code === code)

  const asked = $derived(release.asked)
  let all = $state(false)
  // a release that is out already does not go there again
  const settled = $derived([...(release.view.archive?.uploaded ?? []), ...(release.view.archive?.uncertain ?? [])])
  const free = $derived(release.trackers.filter((t) => !asked.includes(t) && !settled.includes(t.key)))
  const others = $derived(free.filter((t) => all || t.credentials === 'set'))
  const hidden = $derived(free.filter((t) => t.credentials !== 'set').length)

  const warned = $derived(rows.filter((row) => row.problem || hostless(row.name)))
  const warning = $derived(
    !warned.length ? '' : warned.length === 1 ? 'Look at 1 tracker' : `Look at ${warned.length} trackers`,
  )

  const setTrackers = (codes: string[]) => void release.change({ trackers: codes })
  const codes = $derived(asked.map((t) => t.code))
  const hosts = $derived(release.options?.image_hosts ?? [])
  const noHosts = $derived(hosts.every((host) => host === 'Disabled'))
  const hostless = (name: string) => release.homeless.some((t) => t.name === name)
  /** The host it gets when none is picked here, as far as that is known. */
  function automatic(name: string): string {
    const now = release.parts.review.details.hosts?.[name]
    if (release.request.tracker_hosts[name] || !now) return 'Automatic'
    return now === 'Disabled' ? 'None yet: pick one' : `${now} (automatic)`
  }
  const shown = $derived(release.parts.screenshots.details.enabled !== false)
  const clients = $derived(release.options?.clients ?? [])
  const location = $derived(release.parts.review.details.save_path)
</script>

<PartCard title="Trackers" states={[at.state]} summary={asked.map((t) => t.name).join(', ')} {warning} attention>
  {#if release.view.archive && !asked.length}
    <p>Pick the trackers to send it to.</p>
  {:else}
    <PartProblem {release} part="trackers" />
  {/if}

  {#if rows.length}
    <ul class="divide-y rounded-md border">
      {#each rows as row (row.name)}
        {const own = $derived(named(row.code)?.nfo_template)}
        <li class="space-y-2 p-3">
          <div class="flex items-center gap-2">
            {#if row.problem}
              <span class="min-w-0 flex-1 font-medium">{row.label}</span>
            {:else}
              <label class="flex min-w-0 flex-1 items-center gap-2 font-medium">
                <input
                  type="checkbox"
                  class="size-4 accent-primary"
                  checked={release.selected(row)}
                  onchange={(e) => release.select(row, e.currentTarget.checked)}
                />
                <span>{row.label}</span>
              </label>
              <span class="text-xs text-muted-foreground">
                {at.details.checked ? 'No dupes found' : 'Not checked for dupes'}
              </span>
            {/if}
            <Button
              variant="ghost"
              size="icon-sm"
              title="Take it off this release"
              aria-label="Take {row.label} off this release"
              onclick={() => setTrackers(codes.filter((code) => code !== row.code))}
            >
              <XIcon />
            </Button>
          </div>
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
          <div class="grid gap-3 sm:grid-cols-2">
            {#if shown && hosts.length}
              <div>
                <label for="host-{row.name}" class="mb-1 block text-sm text-muted-foreground">Image host</label>
                <select
                  id="host-{row.name}"
                  class={[selectClass, hostless(row.name) && 'border-warning']}
                  aria-describedby={hostless(row.name) ? `host-${row.name}-help` : undefined}
                  value={release.request.tracker_hosts[row.name] ?? ''}
                  onchange={(e) => release.forTracker('tracker_hosts', row.name, e.currentTarget.value)}
                >
                  <option value="">{automatic(row.name)}</option>
                  {#each hosts as host (host)}
                    <option value={host}>{host === 'Disabled' ? 'None: send no screenshots' : host}</option>
                  {/each}
                </select>
                {#if hostless(row.name)}
                  <p id="host-{row.name}-help" class="mt-1 text-sm text-warning">
                    {#if noHosts}
                      No image host is set up, so it gets no screenshots.
                      <a class="text-primary hover:underline" href={router.href('settings', 'image_hosts')}>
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
          </div>
        </li>
      {/each}
    </ul>
  {/if}

  {#if !rows.length && at.state === 'error' && release.options}
    <!-- one without a template stops the check, so it can be given one here too -->
    {#each asked.filter((t) => !t.nfo_template) as tracker (tracker.code)}
      <p class="text-muted-foreground">
        {tracker.name} has no NFO template.
        <a class="text-primary hover:underline" href={router.href('settings', 'tracker')}>Give it one in Settings</a>
      </p>
    {/each}
  {/if}

  {#if others.length || hidden}
    <div class="flex flex-wrap items-center gap-2" role="group" aria-label="Add a tracker">
      {#each others as tracker (tracker.code)}
        <Button size="sm" variant="outline" onclick={() => setTrackers([...codes, tracker.code])}>
          + {tracker.name}{tracker.credentials === 'set' ? '' : ' (not set up)'}
        </Button>
      {/each}
      {#if hidden}
        <Button size="sm" variant="ghost" aria-expanded={all} onclick={() => (all = !all)}>
          {all ? 'Hide the ones not set up' : `${hidden} not set up`}
        </Button>
      {/if}
    </div>
  {/if}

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
</PartCard>
