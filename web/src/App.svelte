<script lang="ts">
  // The shell: asks for the login when the server wants one, then the app.
  // Phase 1 of the web UI (scraps/WEB-UI-PLAN.md): pages come in phase 2.
  import LogOutIcon from '@lucide/svelte/icons/log-out'
  import { ModeWatcher } from 'mode-watcher'
  import { onMount } from 'svelte'
  import * as Card from '$lib/components/ui/card'
  import { Button } from '$lib/components/ui/button'
  import { api, type AuthStatus, type Health } from '$lib/api'
  import LoginForm from './components/LoginForm.svelte'
  import LoginSettings from './components/LoginSettings.svelte'
  import ThemeToggle from './components/ThemeToggle.svelte'

  let health = $state<Health | null>(null)
  let auth = $state<AuthStatus | null>(null)
  let error = $state('')

  onMount(async () => {
    try {
      ;[health, auth] = await Promise.all([api.health(), api.authStatus()])
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    }
  })

  async function logOut() {
    await api.logout()
    location.reload()
  }
</script>

<ModeWatcher />

{#if error}
  <main class="mx-auto max-w-xl p-6">
    <p class="text-destructive" role="alert">Can't reach the NfoForge server: {error}</p>
  </main>
{:else if auth?.required}
  <LoginForm />
{:else if auth && health}
  <div class="flex min-h-full flex-col">
    <header class="flex items-center gap-3 border-b px-4 py-2">
      <img src="/favicon.png" alt="" class="size-7" />
      <h1 class="text-base font-semibold">NfoForge</h1>
      <span class="text-xs text-muted-foreground">{health.version}</span>
      <div class="ml-auto flex items-center gap-1">
        <ThemeToggle />
        {#if auth.logged_in}
          <Button
            variant="ghost"
            size="icon"
            class="text-muted-foreground"
            aria-label="Log out"
            title="Log out"
            onclick={logOut}
          >
            <LogOutIcon />
          </Button>
        {/if}
      </div>
    </header>
    <main class="mx-auto w-full max-w-3xl space-y-6 p-6">
      <Card.Root>
        <Card.Header>
          <Card.Title>The web UI is on its way</Card.Title>
          <Card.Description>
            This is the start of NfoForge's web UI. Profiles, trackers, presets and jobs come next, then uploads. Until
            then, use the command line or the desktop app.
          </Card.Description>
        </Card.Header>
      </Card.Root>
      <LoginSettings bind:status={auth} />
    </main>
  </div>
{/if}
