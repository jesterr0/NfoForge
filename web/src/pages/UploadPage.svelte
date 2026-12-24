<script lang="ts">
  // Where a release starts, or several at once: its path, a preset and its trackers, which open its own page (ReleasePage). Shows the log of
  // a run instead when its address says so. One that is going holds nothing up: more releases can be started meanwhile.
  import PlusIcon from '@lucide/svelte/icons/plus'
  import XIcon from '@lucide/svelte/icons/x'
  import { onMount } from 'svelte'
  import * as Card from '$lib/components/ui/card'
  import { Button } from '$lib/components/ui/button'
  import { api, type Plugins, type Preset, type Tracker } from '$lib/api'
  import { checksClass } from '$lib/form'
  import { router } from '$lib/router.svelte'
  import { runHref, runs } from '$lib/runs.svelte'
  import PathInput from '../components/PathInput.svelte'
  import PluginOptionInput from '../components/PluginOptionInput.svelte'
  import RunPanel from '../components/RunPanel.svelte'

  let { name }: { name: string } = $props()

  const runId = $derived(router.runId)
  let checking = $state(true)
  let trackers = $state<Tracker[]>([])
  let presets = $state<Preset[]>([])
  let pluginInput = $state<Plugins['input']>(null)
  let loadError = $state('')

  // the form
  let paths = $state([''])
  let preset = $state('')
  let picked = $state<string[]>([])
  /** The trackers ticked when no preset names any. */
  let usual: string[] = []
  let pluginOptions = $state<Record<string, string>>({})
  let error = $state('')
  let busy = $state(false)

  onMount(async () => {
    try {
      const [t, p, plugins] = await Promise.all([api.trackers(name), api.presets(name), api.plugins(name)])
      trackers = t
      presets = p
      pluginInput = plugins.input
      pluginOptions = Object.fromEntries((plugins.input?.options ?? []).map((option) => [option.name, '']))
      usual = t.filter((tracker) => tracker.ticked).map((tracker) => tracker.code)
      picked = usual
    } catch (err) {
      loadError = err instanceof Error ? err.message : String(err)
    } finally {
      checking = false
    }
  })

  // a preset's trackers are ticked with it, to change like any others
  function choosePreset() {
    const known = trackers.map((tracker) => tracker.code)
    const named = presets.find((p) => p.name === preset)?.values.trackers?.filter((code) => known.includes(code))
    picked = named?.length ? named : usual
  }

  // the ones not set up are out of the way until asked for, or ticked
  let allTrackers = $state(false)
  const shownTrackers = $derived(
    trackers.filter((t) => allTrackers || t.credentials === 'set' || picked.includes(t.code)),
  )
  const hiddenTrackers = $derived(trackers.length - shownTrackers.length)

  /** What did not start, and why; the others have. */
  let failed = $state<{ path: string; why: string }[]>([])

  async function start(e: SubmitEvent) {
    e.preventDefault()
    busy = true
    error = ''
    failed = []
    // only what is filled in: an empty one would hide the preset's
    const plugin_options = Object.fromEntries(
      Object.entries(pluginOptions).flatMap(([key, value]) => (value.trim() ? [[key, value.trim()]] : [])),
    )
    const given = [...new Set(paths.map((path) => path.trim()).filter(Boolean))]
    const started: string[] = []
    for (const path of given) {
      try {
        const draft = await api.createDraft(name, { path, preset: preset || null, trackers: picked, plugin_options })
        started.push(draft.id)
      } catch (err) {
        failed.push({ path, why: err instanceof Error ? err.message : String(err) })
      }
    }
    busy = false
    if (!failed.length) {
      if (started.length === 1) router.go('releases', started[0])
      else router.go('releases')
    } else if (given.length === 1) {
      error = failed[0].why
      failed = []
    } else {
      startedBefore = started.length
      paths = failed.map((one) => one.path)
    }
  }
  let startedBefore = $state(0)
</script>

{#if checking}
  <p class="text-muted-foreground" role="status">Loading…</p>
{:else if runId}
  <RunPanel id={runId} onnew={() => router.go('upload')} />
{:else}
  {#if runs.current}
    <p class="mb-4 rounded-lg border bg-card p-4 wrap-anywhere">
      <a class="font-medium text-primary underline" href={runHref(runs.current)}>{runs.current.title}</a>
      {runs.current.state === 'waiting'
        ? 'has a question for you'
        : runs.current.draft
          ? 'is uploading'
          : 'is going on'}. A release you start now is worked out once that is done.
    </p>
  {/if}
  <Card.Root>
    <Card.Header>
      <Card.Title>Upload a release</Card.Title>
      <Card.Description>
        A file, folder, full disc folder or disc image on the server. It opens on a page of its own, where everything
        can be changed. Nothing is sent before you press Upload there, unless reviewing is turned off in Settings or by
        the preset.
      </Card.Description>
    </Card.Header>
    <Card.Content>
      {#if loadError}<p class="mb-4 text-destructive" role="alert">{loadError}</p>{/if}
      <form class="grid gap-5" onsubmit={start}>
        <div class="space-y-1.5">
          <label for="upload-path-0" class="text-sm font-medium">{paths.length > 1 ? 'Releases' : 'Release'}</label>
          {#each paths as _, index (index)}
            <div class="flex items-center gap-2">
              <div class="min-w-0 flex-1">
                <PathInput
                  id="upload-path-{index}"
                  label={index ? `Release ${index + 1}` : undefined}
                  required
                  placeholder="/data/The.Movie.2024.1080p.BluRay.x264-GRP.mkv"
                  bind:value={paths[index]}
                  profile={name}
                  onmore={(more) => paths.push(...more)}
                />
              </div>
              {#if paths.length > 1}
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Leave out release {index + 1}"
                  onclick={() => paths.splice(index, 1)}
                >
                  <XIcon />
                </Button>
              {/if}
            </div>
          {/each}
          <Button variant="outline" size="sm" onclick={() => paths.push('')}><PlusIcon />Add another</Button>
          <p class="text-sm text-muted-foreground">A list of paths can be pasted, one on each line.</p>
        </div>

        {#if presets.length}
          <div class="space-y-1.5">
            <label for="upload-preset" class="text-sm font-medium">Preset</label>
            <select
              id="upload-preset"
              class="w-full rounded-md border border-input bg-transparent dark:bg-input/30 px-2 py-1.5"
              bind:value={preset}
              onchange={choosePreset}
            >
              <option value="">None: the profile's settings</option>
              {#each presets as item (item.name)}<option value={item.name}>{item.name}</option>{/each}
            </select>
          </div>
        {/if}

        <fieldset class="space-y-2">
          <legend class="text-sm font-medium">Trackers</legend>
          <div class={checksClass}>
            {#each shownTrackers as tracker (tracker.code)}
              <label class="flex items-center gap-2" title={tracker.name}>
                <input type="checkbox" class="size-4 accent-primary" value={tracker.code} bind:group={picked} />
                <span>{tracker.name}</span>
                {#if tracker.credentials !== 'set'}<span class="text-xs text-warning">not set up</span>{/if}
              </label>
            {:else}
              <p class="col-span-full text-muted-foreground">No tracker is set up in this profile yet.</p>
            {/each}
          </div>
          <p class="text-sm text-muted-foreground">
            {preset ? '' : 'Your picks are kept for the next release. '}A tracker that does not take a release, such as
            a series, is left out of that one.
          </p>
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

        {#if failed.length}
          <div class="space-y-2" role="alert">
            <p>
              {startedBefore ? `Started ${startedBefore}, which are on Releases.` : 'None were started.'} Not these:
            </p>
            <ul class="space-y-1 text-destructive">
              {#each failed as one (one.path)}<li class="wrap-anywhere">{one.path}: {one.why}</li>{/each}
            </ul>
          </div>
        {/if}
        {#if error}<p class="whitespace-pre-wrap text-destructive" role="alert">{error}</p>{/if}
        <Button type="submit" class="w-fit" disabled={busy || Boolean(pluginInput?.problem) || !picked.length}>
          {busy ? 'Starting…' : paths.length > 1 ? `Start ${paths.length} releases` : 'Start'}
        </Button>
      </form>
    </Card.Content>
  </Card.Root>
{/if}
