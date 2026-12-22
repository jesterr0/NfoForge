<script lang="ts">
  // Where a release starts: its path, a preset and its trackers, which open its own page (ReleasePage). Or all in one
  // go, as `nfoforge upload` does it, with every option given here first and the questions asked as they come up. Shows
  // the run that is going (started here, from another tab, or resumed from Releases) instead of the form.
  import ChevronRightIcon from '@lucide/svelte/icons/chevron-right'
  import { onMount } from 'svelte'
  import * as Card from '$lib/components/ui/card'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type Plugins, type Preset, type Tracker, type UploadOptions } from '$lib/api'
  import { router } from '$lib/router.svelte'
  import { runs } from '$lib/runs.svelte'
  import MatchCheck from '../components/MatchCheck.svelte'
  import PathInput from '../components/PathInput.svelte'
  import PluginOptionInput from '../components/PluginOptionInput.svelte'
  import RunPanel from '../components/RunPanel.svelte'

  let { name }: { name: string } = $props()

  let runId = $state<string | null>(router.runId)
  let checking = $state(true)
  let trackers = $state<Tracker[]>([])
  let presets = $state<Preset[]>([])
  let pluginInput = $state<Plugins['input']>(null)
  let loadError = $state('')

  // the form
  let path = $state('')
  let preset = $state('')
  let picked = $state<string[]>([])
  let oneGo = $state(false)
  let more = $state(false)
  let noting = $state(false)
  let tmdb = $state('')
  let imdb = $state('')
  let tvdb = $state('')
  let season = $state('')
  let episode = $state('')
  let rename = $state<'' | 'yes' | 'no'>('')
  let shots = $state<'' | 'count' | 'none'>('')
  let shotCount = $state('')
  let source = $state('')
  let script = $state('')
  let pickShots = $state(true)
  let skipDupes = $state(false)
  // null until changed: then the preset's say, and on without one
  let reviewing = $state<boolean | null>(null)
  let noInject = $state(false)
  let dryRun = $state(false)
  let notes = $state('')
  let pluginOptions = $state<Record<string, string>>({})
  let error = $state('')
  let busy = $state(false)

  onMount(async () => {
    try {
      const [list, t, p, plugins] = await Promise.all([
        api.runs(),
        api.trackers(name),
        api.presets(name),
        api.plugins(name),
      ])
      if (!runId && list.current) runId = list.current
      trackers = t
      presets = p
      pluginInput = plugins.input
      pluginOptions = Object.fromEntries((plugins.input?.options ?? []).map((option) => [option.name, '']))
      picked = t.filter((tracker) => tracker.uploads && tracker.credentials === 'set').map((tracker) => tracker.code)
    } catch (err) {
      loadError = err instanceof Error ? err.message : String(err)
    } finally {
      checking = false
    }
  })

  $effect(() => {
    if (router.runId) runId = router.runId
  })

  let reviewed = $derived(reviewing ?? presets.find((p) => p.name === preset)?.settings.review !== 'false')
  let presetTrackers = $derived(presets.find((p) => p.name === preset)?.settings.trackers ?? '')

  // the ones not set up are out of the way until asked for, or ticked
  let allTrackers = $state(false)
  const shownTrackers = $derived(
    trackers.filter((t) => allTrackers || t.credentials === 'set' || picked.includes(t.code)),
  )
  const hiddenTrackers = $derived(trackers.length - shownTrackers.length)

  const text = (value: string) => value.trim() || null
  const number = (value: string) => (value.trim() ? Number(value) : null)

  async function start(e: SubmitEvent) {
    e.preventDefault()
    busy = true
    error = ''
    const given = {
      path: path.trim(),
      preset: preset || null,
      // none ticked with a preset: the preset's trackers
      trackers: picked.length || !preset ? picked : null,
      // only what is filled in: an empty one would hide the preset's
      plugin_options: Object.fromEntries(
        Object.entries(pluginOptions).flatMap(([key, value]) => (value.trim() ? [[key, value.trim()]] : [])),
      ),
    }
    const options: UploadOptions = {
      ...given,
      tmdb_id: text(tmdb),
      imdb_id: text(imdb),
      tvdb_id: text(tvdb),
      season: number(season),
      episode: number(episode),
      rename: rename === '' ? null : rename === 'yes',
      screenshot_count: shots === 'count' ? number(shotCount) : null,
      no_screenshots: shots === 'none' ? true : null,
      release_notes: text(notes),
      comparison_source: text(source),
      comparison_script: text(script),
      review_screenshots: pickShots || null,
      skip_dupe_check: skipDupes || null,
      review: reviewing,
      no_inject: noInject || null,
      dry_run: dryRun || null,
    }
    try {
      if (!oneGo) {
        router.go('releases', (await api.createDraft(name, given)).id)
        return
      }
      const run = await api.upload(name, options)
      void runs.refresh()
      router.go('upload', run.id)
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }

  function startAnother() {
    runId = null
    router.go('upload')
  }
</script>

{#snippet oneGoChoices()}
  <label class="flex items-center gap-2">
    <input type="checkbox" class="size-4 accent-primary" bind:checked={pickShots} />
    <span>Pick the screenshots myself</span>
  </label>
  <label class="flex items-center gap-2">
    <input
      type="checkbox"
      class="size-4 accent-primary"
      bind:checked={() => reviewed, (checked) => (reviewing = checked)}
    />
    <span>Review the titles and NFOs before anything is sent</span>
  </label>

  <details class="rounded-md border p-3" bind:open={noting}>
    <summary class="flex cursor-pointer items-center gap-1 font-medium">
      <ChevronRightIcon class={['size-4 transition-transform', noting && 'rotate-90']} />Release notes
      {#if notes.trim() && !noting}<span class="ml-2 text-xs font-normal text-primary">added</span>{/if}
    </summary>
    <label for="upload-notes" class="mt-3 mb-1.5 block text-sm text-muted-foreground">
      For this release only. They go where the NFO template has
      <code class="font-mono">{'{{ release_notes }}'}</code>.
    </label>
    <textarea
      id="upload-notes"
      class="field-sizing-content block max-h-96 min-h-24 w-full rounded-md border border-input bg-transparent dark:bg-input/30 px-2.5 py-1.5 font-mono text-sm"
      rows="4"
      bind:value={notes}></textarea>
  </details>
{/snippet}

{#snippet moreOptions()}
  <details bind:open={more} class="rounded-md border p-3">
    <summary class="flex cursor-pointer items-center gap-1 font-medium">
      <ChevronRightIcon class={['size-4 transition-transform', more && 'rotate-90']} />More options
    </summary>
    <div class="mt-4 grid gap-4">
      <div class="grid gap-3 sm:grid-cols-3">
        <div class="space-y-1.5">
          <label for="upload-tmdb" class="text-sm font-medium">TMDB ID</label>
          <Input id="upload-tmdb" bind:value={tmdb} />
        </div>
        <div class="space-y-1.5">
          <label for="upload-imdb" class="text-sm font-medium">IMDb ID</label>
          <Input id="upload-imdb" placeholder="tt…" bind:value={imdb} />
        </div>
        <div class="space-y-1.5">
          <label for="upload-tvdb" class="text-sm font-medium">TVDB ID</label>
          <Input id="upload-tvdb" bind:value={tvdb} />
        </div>
        <div class="space-y-1.5">
          <label for="upload-season" class="text-sm font-medium">Season</label>
          <Input id="upload-season" type="number" min="0" bind:value={season} />
        </div>
        <div class="space-y-1.5">
          <label for="upload-episode" class="text-sm font-medium">Episode</label>
          <Input id="upload-episode" type="number" min="0" bind:value={episode} />
        </div>
      </div>
      <div class="grid gap-3 sm:grid-cols-2">
        <div class="space-y-1.5">
          <label for="upload-rename" class="text-sm font-medium">Rename the files</label>
          <select
            id="upload-rename"
            class="w-full rounded-md border border-input bg-transparent dark:bg-input/30 px-2 py-1.5"
            bind:value={rename}
          >
            <option value="">As the profile says</option>
            <option value="yes">Rename</option>
            <option value="no">Keep the names</option>
          </select>
        </div>
        <div class="space-y-1.5">
          <label for="upload-shots" class="text-sm font-medium">Screenshots</label>
          <div class="flex gap-2">
            <select
              id="upload-shots"
              class="flex-1 rounded-md border border-input bg-transparent dark:bg-input/30 px-2 py-1.5"
              bind:value={shots}
            >
              <option value="">As the profile says</option>
              <option value="count">This many</option>
              <option value="none">None</option>
            </select>
            {#if shots === 'count'}
              <Input class="w-24" type="number" min="1" aria-label="How many" required bind:value={shotCount} />
            {/if}
          </div>
        </div>
      </div>
      <div class="space-y-1.5">
        <label for="upload-source" class="text-sm font-medium">Comparison source (optional)</label>
        <PathInput id="upload-source" pick="file" placeholder="the source it was encoded from" bind:value={source} />
      </div>
      {#if source.trim()}
        <div class="space-y-1.5">
          <label for="upload-script" class="text-sm font-medium">Encode script (optional)</label>
          <PathInput id="upload-script" pick="file" placeholder="for the crop and resize" bind:value={script} />
        </div>
      {/if}
      <div class="flex flex-wrap gap-x-6 gap-y-2">
        <label class="flex items-center gap-2">
          <input type="checkbox" class="size-4 accent-primary" bind:checked={dryRun} />
          <span>Dry run: work it out, upload nothing</span>
        </label>
        <label class="flex items-center gap-2">
          <input type="checkbox" class="size-4 accent-primary" bind:checked={skipDupes} />
          <span>Skip the dupe check</span>
        </label>
        <label class="flex items-center gap-2">
          <input type="checkbox" class="size-4 accent-primary" bind:checked={noInject} />
          <span>Don't add to the torrent client</span>
        </label>
      </div>
    </div>
  </details>
{/snippet}

{#if checking}
  <p class="text-muted-foreground" role="status">Loading…</p>
{:else if runId}
  <RunPanel id={runId} onnew={startAnother} />
{:else}
  <Card.Root>
    <Card.Header>
      <Card.Title>Upload a release</Card.Title>
      <Card.Description>
        A file, folder, full disc folder or disc image on the server.
        {oneGo
          ? 'It is worked out and uploaded in one go; its questions are asked here.'
          : 'It opens on a page of its own, where everything can be changed. Nothing is sent before you press Upload there.'}
      </Card.Description>
    </Card.Header>
    <Card.Content>
      {#if loadError}<p class="mb-4 text-destructive" role="alert">{loadError}</p>{/if}
      <form class="grid gap-5" onsubmit={start}>
        <div class="space-y-1.5">
          <label for="upload-path" class="text-sm font-medium">Release</label>
          <PathInput
            id="upload-path"
            required
            placeholder="/data/The.Movie.2024.1080p.BluRay.x264-GRP.mkv"
            bind:value={path}
          />
          <!-- an input plugin finds the release its own way, so its path may not name one -->
          {#if oneGo && !pluginInput}<div class="pt-1"><MatchCheck {name} {path} bind:tmdb /></div>{/if}
        </div>

        {#if presets.length}
          <div class="space-y-1.5">
            <label for="upload-preset" class="text-sm font-medium">Preset</label>
            <select
              id="upload-preset"
              class="w-full rounded-md border border-input bg-transparent dark:bg-input/30 px-2 py-1.5"
              bind:value={preset}
            >
              <option value="">None: the profile's settings</option>
              {#each presets as item (item.name)}<option value={item.name}>{item.name}</option>{/each}
            </select>
          </div>
        {/if}

        <fieldset class="space-y-2">
          <legend class="text-sm font-medium">Trackers</legend>
          {#if preset && presetTrackers}
            <p class="text-sm text-muted-foreground">
              Untick them all to use the preset's: {presetTrackers}.
            </p>
          {/if}
          <div class="flex flex-wrap gap-x-5 gap-y-2">
            {#each shownTrackers as tracker (tracker.code)}
              <label class="flex items-center gap-2" title={tracker.name}>
                <input type="checkbox" class="size-4 accent-primary" value={tracker.code} bind:group={picked} />
                <span>{tracker.name}</span>
                {#if tracker.credentials !== 'set'}<span class="text-xs text-warning">not set up</span>{/if}
              </label>
            {:else}
              <p class="text-muted-foreground">No tracker is set up in this profile yet.</p>
            {/each}
          </div>
          {#if hiddenTrackers || allTrackers}
            <div class="flex flex-wrap gap-x-4 text-sm">
              <button
                type="button"
                class="text-primary hover:underline"
                aria-expanded={allTrackers}
                onclick={() => (allTrackers = !allTrackers)}
              >
                {allTrackers ? 'Hide the ones not set up' : `Show ${hiddenTrackers} not set up`}
              </button>
              <a class="text-primary hover:underline" href={router.href('settings', 'tracker')}>Set up trackers</a>
            </div>
          {/if}
        </fieldset>

        {#if oneGo}{@render oneGoChoices()}{/if}
        {#if pluginInput?.problem}
          <p class="text-warning" role="alert">{pluginInput.problem}</p>
        {:else if pluginInput?.options.length}
          <details class="rounded-md border p-3">
            <summary class="cursor-pointer font-medium">{pluginInput.name} options</summary>
            <p class="mt-2 text-sm text-muted-foreground">
              {pluginInput.name} reads the release. All optional: it asks for anything it can't find.
            </p>
            <div class="mt-4 grid gap-4">
              {#each pluginInput.options as option (option.name)}
                <PluginOptionInput {option} bind:value={pluginOptions[option.name]} />
              {/each}
            </div>
          </details>
        {/if}

        {#if oneGo}{@render moreOptions()}{/if}
        {#if error}<p class="whitespace-pre-wrap text-destructive" role="alert">{error}</p>{/if}
        <div class="flex flex-wrap items-center gap-3">
          <Button
            type="submit"
            disabled={busy || Boolean(pluginInput?.problem) || (!picked.length && !(preset && presetTrackers))}
          >
            {busy ? 'Starting…' : 'Start'}
          </Button>
          <Button type="button" variant="ghost" onclick={() => (oneGo = !oneGo)}>
            {oneGo ? 'Use the release page instead' : 'Upload in one go instead'}
          </Button>
        </div>
      </form>
    </Card.Content>
  </Card.Root>
{/if}
