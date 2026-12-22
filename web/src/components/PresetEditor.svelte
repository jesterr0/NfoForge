<script lang="ts">
  // One preset: what it gives a release. Whatever is left open here is up to the profile.
  import { onMount, untrack } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type Plugins, type Preset, type PresetValues, type ReleaseOptions, type Tracker } from '$lib/api'
  import { selectClass } from '$lib/form'
  import Modal from './Modal.svelte'
  import PairsInput from './PairsInput.svelte'
  import PluginOptionInput from './PluginOptionInput.svelte'

  let {
    profile,
    was = null,
    start = {},
    note = '',
    onsaved,
    onclose,
  }: {
    profile: string
    /** The preset being changed; null makes a new one. */
    was?: string | null
    start?: PresetValues
    /** Something to know about what it starts with. */
    note?: string
    onsaved: (name: string) => void
    onclose: () => void
  } = $props()

  const id = $props.id()
  let name = $state(untrack(() => was ?? ''))
  // a copy: closing without saving changes nothing
  let given = $state<PresetValues>(untrack(() => structuredClone($state.snapshot(start))))
  let options = $state<Record<string, string>>(untrack(() => ({ ...start.plugin_options })))

  let trackers = $state<Tracker[]>([])
  let release = $state<ReleaseOptions | null>(null)
  let input = $state<Plugins['input']>(null)
  let others = $state<Preset[]>([])
  let error = $state('')
  let busy = $state(false)
  let all = $state(false)

  onMount(async () => {
    try {
      const [t, r, p, plugins] = await Promise.all([
        api.trackers(profile),
        api.releaseOptions(profile),
        api.presets(profile),
        api.plugins(profile),
      ])
      ;[trackers, release, others, input] = [t, r, p, plugins.input]
      options = { ...Object.fromEntries((plugins.input?.options ?? []).map((o) => [o.name, ''])), ...options }
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    }
  })

  const named = $derived(given.trackers ?? [])
  const shown = $derived(trackers.filter((t) => all || t.credentials === 'set' || named.includes(t.code)))
  const unknown = $derived(trackers.length ? named.filter((code) => !trackers.some((t) => t.code === code)) : [])
  const tick = (code: string, on: boolean) =>
    (given.trackers = on ? [...named, code] : named.filter((other) => other !== code))

  const replaces = $derived(others.some((preset) => preset.name === name.trim() && preset.name !== was))

  // the yes-or-no answers, which can also be left to the profile
  type Flag = 'rename' | 'skip_dupe_check' | 'no_inject' | 'review' | 'review_screenshots'
  const FLAGS: { key: Flag; label: string; yes: string; no: string }[] = [
    { key: 'rename', label: 'Rename the files', yes: 'Yes', no: 'No' },
    { key: 'review', label: 'Before it uploads', yes: 'Wait for my review', no: 'Upload by itself once ready' },
    { key: 'skip_dupe_check', label: 'Dupes', yes: "Don't look for dupes", no: 'Look for dupes' },
    { key: 'no_inject', label: 'Torrent client', yes: "Don't add the torrent", no: 'Add the torrent' },
  ]
  const asText = (value: boolean | undefined | null) => (value == null ? '' : value ? 'yes' : 'no')
  const setFlag = (key: Flag, text: string) => (given[key] = text ? text === 'yes' : undefined)

  const shots = $derived(given.no_screenshots ? 'none' : given.screenshot_count ? 'count' : '')
  function setShots(choice: string) {
    given.no_screenshots = choice === 'none' ? true : undefined
    given.screenshot_count = choice === 'count' ? 6 : undefined
  }

  async function save(event: SubmitEvent) {
    event.preventDefault()
    busy = true
    error = ''
    try {
      const plugin_options = Object.fromEntries(Object.entries(options).filter(([, value]) => value.trim()))
      const values = { ...$state.snapshot(given), plugin_options }
      onsaved((await api.savePreset(profile, name.trim(), values, was, replaces)).name)
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }
</script>

{#snippet flag({ key, label, yes, no }: (typeof FLAGS)[number])}
  <div class="space-y-1.5">
    <label for="{id}-{key}" class="text-sm font-medium">{label}</label>
    <select
      id="{id}-{key}"
      class={selectClass}
      value={asText(given[key])}
      onchange={(e) => setFlag(key, e.currentTarget.value)}
    >
      <option value="">As the profile says</option>
      <option value="yes">{yes}</option>
      <option value="no">{no}</option>
    </select>
  </div>
{/snippet}

<Modal title={was ? `Change ${was}` : 'New preset'} class="w-[min(44rem,calc(100vw-2rem))]" {onclose}>
  <form class="flex min-h-0 flex-col" onsubmit={save}>
    <div class="space-y-5 overflow-y-auto overscroll-contain p-4">
      {#if note}<p class="text-sm text-muted-foreground">{note}</p>{/if}
      <div class="space-y-1.5">
        <label for="{id}-name" class="text-sm font-medium">Name</label>
        <Input id="{id}-name" required autocomplete="off" spellcheck="false" placeholder="movies" bind:value={name} />
        {#if replaces}<p class="text-sm text-warning">There is a preset with this name; saving replaces it.</p>{/if}
      </div>

      <fieldset class="space-y-2">
        <legend class="text-sm font-medium">Trackers</legend>
        <p class="text-sm text-muted-foreground">With none ticked, they are picked when a release is started.</p>
        <div class="flex flex-wrap gap-x-5 gap-y-2">
          {#each shown as tracker (tracker.code)}
            <label class="flex items-center gap-2">
              <input
                type="checkbox"
                class="size-4 accent-primary"
                checked={named.includes(tracker.code)}
                onchange={(e) => tick(tracker.code, e.currentTarget.checked)}
              />
              <span>{tracker.name}</span>
            </label>
          {/each}
          {#each unknown as code (code)}
            <label class="flex items-center gap-2 text-warning">
              <input type="checkbox" class="size-4 accent-primary" checked onchange={() => tick(code, false)} />
              <span>{code} (no such tracker)</span>
            </label>
          {/each}
        </div>
        {#if trackers.some((t) => t.credentials !== 'set')}
          <button
            type="button"
            class="text-sm text-primary hover:underline"
            aria-expanded={all}
            onclick={() => (all = !all)}
          >
            {all ? 'Hide the ones not set up' : 'Show the ones not set up'}
          </button>
        {/if}
      </fieldset>

      <div class="grid gap-4 sm:grid-cols-2">
        <div class="space-y-1.5">
          <label for="{id}-shots" class="text-sm font-medium">Screenshots</label>
          <div class="flex gap-2">
            <select id="{id}-shots" class={selectClass} value={shots} onchange={(e) => setShots(e.currentTarget.value)}>
              <option value="">As the profile says</option>
              <option value="count">This many</option>
              <option value="none">None</option>
            </select>
            {#if shots === 'count'}
              <Input
                type="number"
                class="w-20"
                min="1"
                required
                aria-label="How many screenshots"
                bind:value={given.screenshot_count}
              />
            {/if}
          </div>
        </div>
        <div class="space-y-1.5">
          <label for="{id}-host" class="text-sm font-medium">Image host</label>
          <select
            id="{id}-host"
            class={selectClass}
            value={given.image_host ?? ''}
            onchange={(e) => (given.image_host = e.currentTarget.value || undefined)}
          >
            <option value="">The one used last</option>
            {#each release?.image_hosts ?? [] as host (host)}
              <option value={host}>{host === 'Disabled' ? 'None: send no screenshots' : host}</option>
            {/each}
            {#if given.image_host && release && !release.image_hosts.includes(given.image_host)}
              <option value={given.image_host}>{given.image_host} (not set up)</option>
            {/if}
          </select>
        </div>
        {#each FLAGS as item (item.key)}{@render flag(item)}{/each}
      </div>

      <details class="rounded-md border p-3">
        <summary class="cursor-pointer font-medium">More</summary>
        <div class="mt-4 space-y-5">
          <div class="space-y-1.5">
            <label for="{id}-token" class="text-sm font-medium">File name template</label>
            <Input
              id="{id}-token"
              class="font-mono"
              spellcheck="false"
              placeholder="The profile's"
              bind:value={() => given.filename_token ?? '', (text) => (given.filename_token = text || undefined)}
            />
          </div>
          <PairsInput
            label="Token values"
            help="Used in names and titles whatever the files say."
            names="edition"
            bind:value={() => given.token_overrides ?? {}, (pairs) => (given.token_overrides = pairs)}
          />
          <PairsInput
            label="Template answers"
            help="For the prompt_ tokens the NFO templates ask for."
            names="prompt_notes"
            bind:value={() => given.prompt_tokens ?? {}, (pairs) => (given.prompt_tokens = pairs)}
          />
          {#each input?.options ?? [] as option (option.name)}
            <PluginOptionInput {option} bind:value={options[option.name]} />
          {/each}
          <div class="grid gap-4 sm:grid-cols-2">
            <div class="space-y-1.5">
              <label for="{id}-mode" class="text-sm font-medium">On the command line</label>
              <select
                id="{id}-mode"
                class={selectClass}
                value={given.mode ?? ''}
                onchange={(e) => (given.mode = e.currentTarget.value || undefined)}
              >
                <option value="">Nothing said</option>
                <option value="interactive">Ask as it goes</option>
                <option value="safe">Stop at a question, to answer later</option>
                <option value="unattended">Fail at a question</option>
              </select>
            </div>
            {@render flag({
              key: 'review_screenshots',
              label: 'Screenshots, on the command line',
              yes: 'Pick them on a page',
              no: 'Pick them automatically',
            })}
          </div>
        </div>
      </details>
    </div>
    <div class="flex flex-wrap items-center justify-end gap-2 border-t p-4">
      {#if error}<p class="w-full text-destructive wrap-anywhere" role="alert">{error}</p>{/if}
      <Button variant="outline" onclick={onclose}>Cancel</Button>
      <Button type="submit" disabled={busy}>{replaces ? 'Replace preset' : 'Save preset'}</Button>
    </div>
  </form>
</Modal>
