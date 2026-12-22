<script lang="ts">
  // The profile's plugins: what each adds, what it is picked for, and why one did not load.
  import { api, type PluginInfo } from '$lib/api'
  import { router } from '$lib/router.svelte'
  import Loader from '../components/Loader.svelte'

  let { name }: { name: string } = $props()

  const statusText: Record<PluginInfo['status'], string> = {
    loaded: 'Loaded',
    failed: 'Failed to load',
    missing: 'Not loaded',
  }
  const statusClass: Record<PluginInfo['status'], string> = {
    loaded: 'text-success',
    failed: 'text-destructive',
    missing: 'text-warning',
  }
</script>

<Loader load={() => api.plugins(name)}>
  {#snippet children(data)}
    {#if !data.enabled}
      <p>
        Plugins are off in this profile. Turn on <strong>Enable plugins</strong> under General in
        <a class="underline" href={router.href('settings')}>Settings</a>.
      </p>
    {:else}
      {#if data.input?.problem}
        <p class="mb-4 text-warning" role="alert">{data.input.problem}</p>
      {/if}
      <ul class="space-y-3">
        {#each data.plugins as plugin, index (index)}
          <li class="space-y-1 rounded-lg border bg-card p-4">
            <p class="flex flex-wrap items-baseline gap-x-2">
              <span class="font-medium break-all">{plugin.name}</span>
              <span class="text-sm text-muted-foreground">{plugin.version}</span>
              <span class={['ml-auto text-sm', statusClass[plugin.status]]}>{statusText[plugin.status]}</span>
            </p>
            {#if plugin.description}<p>{plugin.description}</p>{/if}
            {#if plugin.problem}<p class="break-words whitespace-pre-wrap">{plugin.problem}</p>{/if}
            {#if plugin.provides.length}
              <p class="text-sm text-muted-foreground">Provides: {plugin.provides.join(', ')}</p>
            {/if}
            {#if plugin.picked_for.length}
              <p class="text-sm text-muted-foreground">Picked for: {plugin.picked_for.join(', ')}</p>
            {/if}
            {#if plugin.source}
              <p class="font-mono text-xs break-all text-muted-foreground">{plugin.source}</p>
            {/if}
          </li>
        {:else}
          <li class="text-muted-foreground">No plugins found.</li>
        {/each}
      </ul>
      <p class="mt-3 text-muted-foreground">
        Pick which plugin does what under Plugins in <a class="underline" href={router.href('settings')}>Settings</a>.
      </p>
    {/if}
    <p class="mt-3 text-muted-foreground">
      Plugins are loaded from <span class="font-mono break-all">{data.folders.join(', ')}</span>. Restart the server
      after adding or updating one.
    </p>
  {/snippet}
</Loader>
