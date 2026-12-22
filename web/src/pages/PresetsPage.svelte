<script lang="ts">
  // `nfoforge presets`: each preset and only the settings it gives; the rest come from the profile.
  import * as Card from '$lib/components/ui/card'
  import { api } from '$lib/api'
  import Loader from '../components/Loader.svelte'

  let { name }: { name: string } = $props()
</script>

<Loader load={() => api.presets(name)}>
  {#snippet children(presets)}
    {#if presets.length === 0}
      <p class="text-muted-foreground">
        No presets. Add a <code>[presets.NAME]</code> table to the profile (<code>nfoforge config edit</code>).
      </p>
    {:else}
      <div class="grid gap-4 md:grid-cols-2">
        {#each presets as preset (preset.name)}
          <Card.Root>
            <Card.Header><Card.Title class="font-mono">{preset.name}</Card.Title></Card.Header>
            <Card.Content>
              {#if Object.keys(preset.settings).length}
                <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
                  {#each Object.entries(preset.settings) as [key, value] (key)}
                    <dt class="text-muted-foreground">{key}</dt>
                    <dd class="break-all">{value}</dd>
                  {/each}
                </dl>
              {:else}
                <p class="text-muted-foreground">Sets nothing.</p>
              {/if}
            </Card.Content>
          </Card.Root>
        {/each}
      </div>
    {/if}
  {/snippet}
</Loader>
