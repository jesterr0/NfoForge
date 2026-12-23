<script lang="ts">
  // Where screenshots are uploaded: the hosts NfoForge knows, and the user's own Chevereto sites.
  import PlusIcon from '@lucide/svelte/icons/plus'
  import { Button } from '$lib/components/ui/button'
  import type { SettingField, Site } from '$lib/api'
  import { valueOf, type SectionProps } from '$lib/form'
  import SecretInput from '../SecretInput.svelte'
  import SettingsCard from '../SettingsCard.svelte'
  import SitesInput from '../SitesInput.svelte'

  let { group, edits = $bindable() }: SectionProps = $props()

  const v3 = $derived(group.fields.find((f) => f.path.endsWith('chevereto_v3')))
  const v4 = $derived(group.fields.find((f) => f.path.endsWith('chevereto_v4')))
  const sites = (field: SettingField | undefined) => (valueOf(field, edits) ?? []) as Site[]

  function put(field: SettingField, value: unknown) {
    if (JSON.stringify(value) === JSON.stringify(field.value)) delete edits[field.path]
    else edits[field.path] = value
  }
  const add = (field: SettingField | undefined, site: Partial<Site> = {}) =>
    field && put(field, [...sites(field), { label: '', base_url: '', enabled: true, ...site }])
</script>

<SettingsCard title="Image hosts" note="Trackers upload their screenshots to one of the hosts ticked here." flush>
  <ul class="divide-y">
    {#each group.groups as host (host.path)}
      {const on = $derived(host.fields.find((f) => f.key === 'enabled'))}
      {const key = $derived(host.fields.find((f) => f.kind === 'secret'))}
      <li class="grid items-center gap-x-8 gap-y-2 px-4 py-3 sm:grid-cols-2">
        {#if on}
          <label class="flex items-center gap-2">
            <input
              type="checkbox"
              class="size-4 accent-primary"
              checked={Boolean(valueOf(on, edits))}
              onchange={(e) => put(on, e.currentTarget.checked)}
            />
            <span class={{ 'font-medium': on.path in edits }}>{host.title}</span>
          </label>
        {/if}
        {#if key}
          <div class="flex items-center gap-3">
            <label for="setting-{key.path}" class="shrink-0 text-sm text-muted-foreground">API key</label>
            <div class="flex-1">
              <SecretInput
                id="setting-{key.path}"
                set={Boolean(key.set)}
                value={key.path in edits ? String(edits[key.path]) : undefined}
                onchange={(typed) => {
                  if (typed === undefined) delete edits[key.path]
                  else edits[key.path] = typed
                }}
              />
            </div>
          </div>
        {:else}
          <p class="text-sm text-muted-foreground">No account needed.</p>
        {/if}
      </li>
    {/each}
  </ul>
</SettingsCard>

<SettingsCard
  title="Your Chevereto sites"
  note="Chevereto is the software many private image hosts run. Add the ones you have an account on: V4 sites upload with an API key, older V3 sites with your login."
>
  <div class="space-y-3">
    {#if v4}<SitesInput version="V4" value={sites(v4)} onchange={(value) => put(v4, value)} />{/if}
    {#if v3}<SitesInput version="V3" value={sites(v3)} onchange={(value) => put(v3, value)} />{/if}
    {#if !sites(v4).length && !sites(v3).length}<p class="text-muted-foreground">None yet.</p>{/if}
    <div class="flex flex-wrap gap-2">
      <Button
        variant="outline"
        size="sm"
        onclick={() => add(v4, { label: 'PTScreens', base_url: 'https://ptscreens.com/' })}
      >
        <PlusIcon />PTScreens
      </Button>
      <Button variant="outline" size="sm" onclick={() => add(v4)}><PlusIcon />Chevereto V4 site</Button>
      <Button variant="outline" size="sm" onclick={() => add(v3)}><PlusIcon />Chevereto V3 site</Button>
    </div>
  </div>
</SettingsCard>
