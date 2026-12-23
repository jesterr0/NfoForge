<script lang="ts">
  // In the side menu when an installed plugin has an update. Nothing is installed by itself: it leads to the list.
  import PlugIcon from '@lucide/svelte/icons/plug'
  import { onMount } from 'svelte'
  import { buttonVariants } from '$lib/components/ui/button'
  import { pluginUpdates } from '$lib/plugin-updates.svelte'
  import { router } from '$lib/router.svelte'
  import { cn } from '$lib/utils'
  import Tip from './Tip.svelte'

  let { profile, compact }: { profile: string; compact: boolean } = $props()

  const HOUR = 60 * 60 * 1000
  const count = $derived(pluginUpdates.names.length)
  const label = $derived(`${count} plugin update${count === 1 ? '' : 's'}`)

  $effect(() => {
    void pluginUpdates.look(profile)
  })
  onMount(() => {
    const timer = setInterval(() => pluginUpdates.look(profile), HOUR)
    return () => clearInterval(timer)
  })
</script>

{#if count}
  <div class="mb-3 px-2">
    <Tip side="right" class="grid" text={compact ? label : pluginUpdates.names.join(', ')}>
      <a
        href={router.href('settings', 'plugins')}
        class={cn(
          buttonVariants({ variant: 'outline', size: compact ? 'icon' : 'sm' }),
          !compact && 'justify-start gap-2',
        )}
        aria-label={compact ? label : undefined}
        onclick={() => (pluginUpdates.wanted = true)}
      >
        <PlugIcon class="text-primary" />{#if !compact}{label}{/if}
      </a>
    </Tip>
  </div>
{/if}
