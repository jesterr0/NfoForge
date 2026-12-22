<script lang="ts">
  // Light, dark, or the system's: one button that steps through them.
  import MonitorIcon from '@lucide/svelte/icons/monitor'
  import MoonIcon from '@lucide/svelte/icons/moon'
  import SunIcon from '@lucide/svelte/icons/sun'
  import { setMode, userPrefersMode } from 'mode-watcher'
  import { Button } from '$lib/components/ui/button'

  const next = { system: 'light', light: 'dark', dark: 'system' } as const
  const label = { system: 'Theme: system', light: 'Theme: light', dark: 'Theme: dark' } as const
  let mode = $derived(userPrefersMode.current)
</script>

<Button
  variant="ghost"
  size="icon"
  class="text-muted-foreground"
  aria-label={label[mode]}
  title={label[mode]}
  onclick={() => setMode(next[mode])}
>
  {#if mode === 'light'}<SunIcon />{:else if mode === 'dark'}<MoonIcon />{:else}<MonitorIcon />{/if}
</Button>
