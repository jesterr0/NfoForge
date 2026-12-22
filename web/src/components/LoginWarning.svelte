<script lang="ts">
  // Above every page while other devices can reach NfoForge and nothing asks them who they are.
  import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert'
  import { Button } from '$lib/components/ui/button'
  import type { AuthStatus } from '$lib/api'
  import { router } from '$lib/router.svelte'

  let { auth }: { auth: AuthStatus } = $props()

  const KEY = 'nfoforge.noLoginIsFine'
  let fine = $state(localStorage.getItem(KEY) === '1')

  function hide() {
    localStorage.setItem(KEY, '1')
    fine = true
  }
</script>

{#if !auth.enabled && !auth.listening_locally && !fine}
  <section
    aria-label="No login is set"
    class="flex flex-wrap items-center gap-3 rounded-lg border border-warning/50 bg-card p-4"
  >
    <TriangleAlertIcon class="size-5 shrink-0 text-warning" aria-hidden="true" />
    <p class="min-w-0 flex-1 basis-60">
      <span class="font-medium">No login is set.</span> Other devices can open this page, and whoever does can upload with
      your trackers.
    </p>
    <div class="flex flex-wrap gap-2">
      <Button size="sm" href={router.href('settings', 'access')}>Set a login</Button>
      <Button size="sm" variant="ghost" onclick={hide}>Don't show again</Button>
    </div>
  </section>
{/if}
