<script lang="ts">
  // The Radarrs, Sonarrs and Scryers that are asked what a release is, or the group's Enc0re sites, as many of each as
  // there are. Each is tested with what is on the form, saved or not.
  import PlusIcon from '@lucide/svelte/icons/plus'
  import TrashIcon from '@lucide/svelte/icons/trash-2'
  import { tick } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type Site } from '$lib/api'
  import { profile } from '$lib/profile.svelte'
  import SecretInput from './SecretInput.svelte'

  let {
    value,
    onchange,
    enc0re = false,
  }: { value: Site[]; onchange: (value: Site[]) => void; enc0re?: boolean } = $props()

  const LIBRARIES = [
    { id: 'radarr', title: 'Radarr', address: 'http://localhost:7878' },
    { id: 'sonarr', title: 'Sonarr', address: 'http://localhost:8989' },
    { id: 'scryer', title: 'Scryer', address: 'http://address:port' },
  ]
  const APPS = $derived(enc0re ? [{ id: 'enc0re', title: 'Enc0re', address: 'https://claims.example.org' }] : LIBRARIES)
  const keyName = $derived(enc0re ? 'API token' : 'API key')
  const appOf = (site: Site) => APPS.find((app) => app.id === site.app) ?? APPS[0]

  const id = $props.id()
  let list = $state<HTMLUListElement>()
  let busy = $state('')
  let said = $state<Record<string, { text: string; failed: boolean }>>({})
  const keyOf = (site: Site, index: number) => site.id ?? `new-${index}`

  function put(index: number, change: Partial<Site>) {
    delete said[keyOf(value[index], index)]
    onchange(value.map((old, i) => (i === index ? { ...old, ...change } : old)))
  }
  function putKey(index: number, typed: string | undefined) {
    const { api_key: _, ...site } = value[index]
    delete said[keyOf(value[index], index)]
    onchange(value.map((old, i) => (i !== index ? old : typed === undefined ? site : { ...site, api_key: typed })))
  }

  async function add(app: (typeof APPS)[number]) {
    const taken = new Set(value.map((site) => site.label))
    let label = app.title
    for (let n = 2; taken.has(label); n++) label = `${app.title} ${n}`
    const site = { label, base_url: '', enabled: true }
    onchange([...value, enc0re ? { ...site, claim: false } : { ...site, app: app.id }])
    await tick()
    list?.lastElementChild?.querySelector<HTMLInputElement>('input[type=url]')?.focus()
  }

  function remove(index: number) {
    // new ones go by their place, which this changes
    said = {}
    onchange(value.filter((_, i) => i !== index))
  }

  async function test(site: Site, index: number) {
    if (!profile.current) return
    const key = keyOf(site, index)
    busy = key
    delete said[key]
    try {
      // the saved key is never sent to the page, and is used when this is blank
      const asked = { url: site.base_url, api_key: site.api_key ?? '', id: site.id ?? '' }
      const { found } = enc0re
        ? await api.testEnc0re(profile.current, asked)
        : await api.testLibrary(profile.current, { app: appOf(site).id, ...asked })
      said[key] = { text: enc0re ? `You are ${found}.` : `${found} answers.`, failed: false }
    } catch (err) {
      said[key] = { text: err instanceof Error ? err.message : String(err), failed: true }
    } finally {
      busy = ''
    }
  }
</script>

<div class="space-y-3">
  {#if value.length}
    <ul bind:this={list} class="space-y-3">
      {#each value as site, index (keyOf(site, index))}
        {const app = $derived(appOf(site))}
        {const result = $derived(said[keyOf(site, index)])}
        {const name = $derived(site.label || `this ${app.title}`)}
        <li class="space-y-3 rounded-md border bg-background/50 p-3">
          <div class="flex flex-wrap items-center gap-3">
            <label class="flex items-center gap-2 font-medium">
              <input
                type="checkbox"
                class="size-4 accent-primary"
                checked={site.enabled}
                onchange={(e) => put(index, { enabled: e.currentTarget.checked })}
              />
              <span class="wrap-anywhere">{site.label || `New ${app.title}`}</span>
            </label>
            <span class="rounded border px-1.5 text-xs text-muted-foreground">{app.title}</span>
            <div class="ml-auto flex items-center gap-1">
              <Button
                variant="outline"
                size="sm"
                aria-label="Test {name}"
                disabled={Boolean(busy)}
                onclick={() => test(site, index)}
              >
                {busy === keyOf(site, index) ? 'Asking…' : 'Test'}
              </Button>
              <Button variant="ghost" size="icon" aria-label="Remove {name}" onclick={() => remove(index)}>
                <TrashIcon />
              </Button>
            </div>
          </div>
          <div class="grid gap-3 sm:grid-cols-2">
            <div class="space-y-1.5">
              <label for="{id}-label-{index}" class="text-sm text-muted-foreground">Name</label>
              <Input
                id="{id}-label-{index}"
                value={site.label}
                oninput={(e) => put(index, { label: e.currentTarget.value })}
              />
            </div>
            <div class="space-y-1.5">
              <label for="{id}-url-{index}" class="text-sm text-muted-foreground">Address</label>
              <Input
                id="{id}-url-{index}"
                type="url"
                placeholder={app.address}
                value={site.base_url}
                oninput={(e) => put(index, { base_url: e.currentTarget.value })}
              />
            </div>
            <div class="space-y-1.5">
              <label for="{id}-key-{index}" class="text-sm text-muted-foreground">{keyName}</label>
              <SecretInput
                id="{id}-key-{index}"
                set={Boolean(site.set?.includes('api_key'))}
                value={site.api_key}
                onchange={(typed) => putKey(index, typed)}
              />
            </div>
          </div>
          {#if enc0re}
            <label class="flex items-start gap-2">
              <input
                type="checkbox"
                class="mt-0.5 size-4 accent-primary"
                checked={Boolean(site.claim)}
                onchange={(e) => put(index, { claim: e.currentTarget.checked })}
              />
              <span>
                Claim what I upload, or renew my claim on it
                <span class="block text-xs text-muted-foreground">Takes a token with read and write access.</span>
              </span>
            </label>
          {/if}
          <p class={['text-sm', result?.failed ? 'text-destructive' : 'text-success']} role="status">
            {result?.text ?? ''}
          </p>
        </li>
      {/each}
    </ul>
  {/if}
  <div class="flex flex-wrap gap-2">
    {#each APPS as app (app.id)}
      <Button variant="outline" size="sm" onclick={() => add(app)}><PlusIcon />{app.title}</Button>
    {/each}
  </div>
</div>
