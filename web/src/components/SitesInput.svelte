<script lang="ts">
  // Chevereto sites of one version: V3 logs in with a user name and password, V4 with an API key.
  import TrashIcon from '@lucide/svelte/icons/trash-2'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import type { Site } from '$lib/api'
  import SecretInput from './SecretInput.svelte'

  let { version, value, onchange }: { version: 'V3' | 'V4'; value: Site[]; onchange: (value: Site[]) => void } =
    $props()

  const id = $props.id()
  const secret = $derived(version === 'V3' ? ('password' as const) : ('api_key' as const))

  const put = (index: number, change: Partial<Site>) =>
    onchange(value.map((old, i) => (i === index ? { ...old, ...change } : old)))
  function putSecret(index: number, typed: string | undefined) {
    const { [secret]: _, ...site } = value[index]
    onchange(value.map((old, i) => (i !== index ? old : typed === undefined ? site : { ...site, [secret]: typed })))
  }
</script>

<ul class="space-y-3">
  {#each value as site, index (site.id ?? `new-${index}`)}
    <li class="space-y-3 rounded-md border bg-background/50 p-3">
      <div class="flex items-center gap-3">
        <label class="flex items-center gap-2 font-medium">
          <input
            type="checkbox"
            class="size-4 accent-primary"
            checked={site.enabled}
            onchange={(e) => put(index, { enabled: e.currentTarget.checked })}
          />
          <span class="wrap-anywhere">{site.label || 'New site'}</span>
        </label>
        <span class="rounded border px-1.5 text-xs text-muted-foreground">Chevereto {version}</span>
        <Button
          class="ml-auto"
          variant="ghost"
          size="icon"
          aria-label="Remove {site.label || 'this site'}"
          onclick={() => onchange(value.filter((_, i) => i !== index))}
        >
          <TrashIcon />
        </Button>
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
            placeholder="https://images.example.com/"
            value={site.base_url}
            oninput={(e) => put(index, { base_url: e.currentTarget.value })}
          />
        </div>
        {#if version === 'V3'}
          <div class="space-y-1.5">
            <label for="{id}-user-{index}" class="text-sm text-muted-foreground">User name</label>
            <Input
              id="{id}-user-{index}"
              autocomplete="off"
              value={site.user ?? ''}
              oninput={(e) => put(index, { user: e.currentTarget.value })}
            />
          </div>
        {/if}
        <div class="space-y-1.5">
          <label for="{id}-secret-{index}" class="text-sm text-muted-foreground">
            {version === 'V3' ? 'Password' : 'API key'}
          </label>
          <SecretInput
            id="{id}-secret-{index}"
            set={Boolean(site.set?.includes(secret))}
            value={site[secret]}
            onchange={(typed) => putSecret(index, typed)}
          />
        </div>
      </div>
    </li>
  {/each}
</ul>
