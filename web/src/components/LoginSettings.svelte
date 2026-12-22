<script lang="ts">
  // The optional login: off by default. "Local" skips it for this machine and
  // the home network, the way Sonarr and Radarr do.
  import * as Card from '$lib/components/ui/card'
  import { Button } from '$lib/components/ui/button'
  import { Input } from '$lib/components/ui/input'
  import { api, type AuthStatus } from '$lib/api'

  let { status = $bindable() }: { status: AuthStatus } = $props()

  let enabled = $state(status.enabled)
  let username = $state(status.username ?? '')
  let password = $state('')
  let required = $state<'enabled' | 'local'>(status.mode ?? 'local')
  let trustCgnat = $state(status.trust_cgnat)
  let error = $state('')
  let saved = $state('')
  let busy = $state(false)

  async function save(e: SubmitEvent) {
    e.preventDefault()
    busy = true
    error = ''
    saved = ''
    try {
      status = await api.saveLogin(
        enabled
          ? { enabled: true, username, password: password || undefined, required, trust_cgnat: trustCgnat }
          : { enabled: false },
      )
      password = ''
      saved = status.enabled ? 'Login saved.' : 'Login turned off.'
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    } finally {
      busy = false
    }
  }
</script>

<Card.Root>
  <Card.Header>
    <Card.Title>Login</Card.Title>
    <Card.Description>
      Off by default. Without it, anyone who can reach this address can use NfoForge. Plain HTTP sends the password as
      it is: keep NfoForge on your own network, or behind a proxy with HTTPS.
    </Card.Description>
  </Card.Header>
  <Card.Content>
    <form class="space-y-4" onsubmit={save}>
      <label class="flex items-center gap-2">
        <input type="checkbox" bind:checked={enabled} class="size-4 accent-primary" />
        <span>Ask for a login</span>
      </label>
      {#if enabled}
        <div class="grid gap-4 sm:grid-cols-2">
          <div class="space-y-1.5">
            <label for="login-set-username" class="text-sm font-medium">Username</label>
            <Input id="login-set-username" autocomplete="username" required bind:value={username} />
          </div>
          <div class="space-y-1.5">
            <label for="login-set-password" class="text-sm font-medium">
              {status.enabled ? 'New password (leave empty to keep it)' : 'Password'}
            </label>
            <Input
              id="login-set-password"
              type="password"
              autocomplete="new-password"
              minlength={6}
              required={!status.enabled}
              bind:value={password}
            />
          </div>
        </div>
        <fieldset class="space-y-2">
          <legend class="text-sm font-medium">Ask for it</legend>
          <label class="flex items-center gap-2">
            <input type="radio" value="local" bind:group={required} class="accent-primary" />
            <span>Only away from home (this machine and the local network skip it)</span>
          </label>
          <label class="flex items-center gap-2">
            <input type="radio" value="enabled" bind:group={required} class="accent-primary" />
            <span>Always</span>
          </label>
        </fieldset>
        {#if required === 'local'}
          <label class="flex items-center gap-2">
            <input type="checkbox" bind:checked={trustCgnat} class="size-4 accent-primary" />
            <span>Count mesh VPN addresses (Tailscale, 100.64.0.0/10) as local</span>
          </label>
        {/if}
      {/if}
      <div class="flex items-center gap-3">
        <Button type="submit" disabled={busy}>Save</Button>
        {#if error}<p class="text-sm text-destructive" role="alert">{error}</p>{/if}
        {#if saved}<p class="text-sm text-success" role="status">{saved}</p>{/if}
      </div>
    </form>
  </Card.Content>
</Card.Root>
