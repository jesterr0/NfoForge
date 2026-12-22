<script lang="ts">
  // The shell: asks for the login when the server wants one, then the pages, each reading the chosen profile.
  import BriefcaseIcon from '@lucide/svelte/icons/briefcase'
  import ClipboardCheckIcon from '@lucide/svelte/icons/clipboard-check'
  import LayersIcon from '@lucide/svelte/icons/layers'
  import LogOutIcon from '@lucide/svelte/icons/log-out'
  import PuzzleIcon from '@lucide/svelte/icons/puzzle'
  import RadioTowerIcon from '@lucide/svelte/icons/radio-tower'
  import SearchIcon from '@lucide/svelte/icons/search'
  import SettingsIcon from '@lucide/svelte/icons/settings'
  import UploadIcon from '@lucide/svelte/icons/upload'
  import { ModeWatcher } from 'mode-watcher'
  import { onMount, type Component } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { api, type AuthStatus, type Health } from '$lib/api'
  import { profile } from '$lib/profile.svelte'
  import { router, type Page } from '$lib/router.svelte'
  import LoginForm from './components/LoginForm.svelte'
  import LoginSettings from './components/LoginSettings.svelte'
  import ThemeToggle from './components/ThemeToggle.svelte'
  import JobsPage from './pages/JobsPage.svelte'
  import PluginsPage from './pages/PluginsPage.svelte'
  import PresetsPage from './pages/PresetsPage.svelte'
  import ProfilePage from './pages/ProfilePage.svelte'
  import SearchPage from './pages/SearchPage.svelte'
  import SettingsPage from './pages/SettingsPage.svelte'
  import TrackersPage from './pages/TrackersPage.svelte'
  import UploadPage from './pages/UploadPage.svelte'

  let health = $state<Health | null>(null)
  let auth = $state<AuthStatus | null>(null)
  let error = $state('')

  const nav: { page: Page; label: string; icon: Component }[] = [
    { page: 'upload', label: 'Upload', icon: UploadIcon },
    { page: 'profile', label: 'Profile', icon: ClipboardCheckIcon },
    { page: 'trackers', label: 'Trackers', icon: RadioTowerIcon },
    { page: 'presets', label: 'Presets', icon: LayersIcon },
    { page: 'plugins', label: 'Plugins', icon: PuzzleIcon },
    { page: 'jobs', label: 'Jobs', icon: BriefcaseIcon },
    { page: 'search', label: 'Search', icon: SearchIcon },
    { page: 'settings', label: 'Settings', icon: SettingsIcon },
  ]
  let heading = $derived(nav.find((item) => item.page === router.page)?.label ?? '')

  onMount(async () => {
    try {
      ;[health, auth] = await Promise.all([api.health(), api.authStatus()])
      if (!auth.required) await profile.load()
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
  <div class="flex min-h-full">
    <nav class="flex w-52 shrink-0 flex-col gap-1 border-r p-3" aria-label="Pages">
      <div class="mb-3 flex items-center gap-2 px-2">
        <img src="/favicon.png" alt="" class="size-7" />
        <span class="text-base font-semibold">NfoForge</span>
        <span class="text-xs text-muted-foreground">{health.version}</span>
      </div>
      {#if profile.info && profile.info.profiles.length > 1}
        <label for="profile-select" class="px-2 text-xs text-muted-foreground">Profile</label>
        <select
          id="profile-select"
          class="mx-1 mb-3 rounded-md border bg-background px-2 py-1.5"
          value={profile.current}
          onchange={(e) => profile.choose(e.currentTarget.value)}
        >
          {#each profile.info.profiles as name (name)}<option value={name}>{name}</option>{/each}
        </select>
      {:else if profile.current}
        <p class="mb-3 px-2 text-xs text-muted-foreground">Profile: {profile.current}</p>
      {/if}
      {#each nav as item (item.page)}
        <a
          href={router.href(item.page)}
          class="flex items-center gap-3 rounded-md px-3 py-2 hover:bg-accent {router.page === item.page
            ? 'bg-accent font-medium'
            : 'text-muted-foreground'}"
          aria-current={router.page === item.page ? 'page' : undefined}
        >
          <item.icon class="size-4" />{item.label}
        </a>
      {/each}
      <div class="mt-auto flex items-center gap-1 px-1">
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
    </nav>
    <main class="w-full max-w-4xl space-y-6 p-6">
      <h1 class="text-xl font-semibold">{heading}</h1>
      {#if router.page === 'settings'}
        {#if profile.current}
          {#key profile.current}<SettingsPage name={profile.current} />{/key}
        {/if}
        <LoginSettings bind:status={auth} />
      {:else if profile.error}
        <p class="text-destructive" role="alert">{profile.error}</p>
      {:else if !profile.info}
        <p class="text-muted-foreground" role="status">Loading…</p>
      {:else if !profile.current}
        <p>No config profile exists yet. Create one on the server with <code>nfoforge setup</code>.</p>
      {:else}
        {#key profile.current}
          {#if router.page === 'upload'}
            <UploadPage name={profile.current} />
          {:else if router.page === 'profile'}
            <ProfilePage name={profile.current} info={profile.info} />
          {:else if router.page === 'trackers'}
            <TrackersPage name={profile.current} />
          {:else if router.page === 'presets'}
            <PresetsPage name={profile.current} />
          {:else if router.page === 'plugins'}
            <PluginsPage name={profile.current} />
          {:else if router.page === 'jobs'}
            <JobsPage name={profile.current} />
          {:else if router.page === 'search'}
            <SearchPage name={profile.current} />
          {/if}
        {/key}
      {/if}
    </main>
  </div>
{/if}
