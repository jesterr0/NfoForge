<script lang="ts">
  // Shown instead of the app when the server asks this browser to log in.
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api } from '$lib/api'
  import ThemeToggle from './ThemeToggle.svelte'

  let username = $state('')
  let password = $state('')
  let error = $state('')
  let busy = $state(false)

  async function submit(e: SubmitEvent) {
    e.preventDefault()
    busy = true
    error = ''
    try {
      await api.login(username, password)
      location.reload() // start over with the session
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
      password = ''
      busy = false
    }
  }
</script>

<div class="fixed inset-0 flex items-center justify-center bg-background p-6">
  <div class="absolute top-3 right-3"><ThemeToggle /></div>
  <form class="w-full max-w-xs space-y-4" onsubmit={submit} aria-labelledby="login-heading">
    <div class="flex flex-col items-center gap-2 text-center">
      <img src="/favicon.png" alt="" class="size-12" />
      <h1 id="login-heading" class="text-xl font-semibold">NfoForge</h1>
      <p class="text-sm text-muted-foreground">Log in to continue.</p>
    </div>
    <div class="space-y-1.5">
      <label for="login-username" class="text-sm font-medium">Username</label>
      <!-- svelte-ignore a11y_autofocus -->
      <Input id="login-username" autocomplete="username" autofocus required bind:value={username} />
    </div>
    <div class="space-y-1.5">
      <label for="login-password" class="text-sm font-medium">Password</label>
      <Input id="login-password" type="password" autocomplete="current-password" required bind:value={password} />
    </div>
    {#if error}<p class="text-sm text-destructive" role="alert">{error}</p>{/if}
    <Button type="submit" class="w-full" disabled={busy}>{busy ? 'Logging in…' : 'Log in'}</Button>
  </form>
</div>
