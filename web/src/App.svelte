<script lang="ts">
  // The shell: asks for the login when the server wants one, then the side menu with the run going on, and the pages.
  import CircleHelpIcon from '@lucide/svelte/icons/circle-help'
  import FlagIcon from '@lucide/svelte/icons/flag'
  import LayersIcon from '@lucide/svelte/icons/layers'
  import LibraryIcon from '@lucide/svelte/icons/library'
  import LogOutIcon from '@lucide/svelte/icons/log-out'
  import PanelLeftCloseIcon from '@lucide/svelte/icons/panel-left-close'
  import PanelLeftOpenIcon from '@lucide/svelte/icons/panel-left-open'
  import SettingsIcon from '@lucide/svelte/icons/settings'
  import UploadIcon from '@lucide/svelte/icons/upload'
  import { ModeWatcher } from 'mode-watcher'
  import { onMount, tick, type Component } from 'svelte'
  import { Button, buttonVariants } from '$lib/components/ui/button'
  import { Toaster } from '$lib/components/ui/sonner'
  import * as Tooltip from '$lib/components/ui/tooltip'
  import { api, type AuthStatus, type Health } from '$lib/api'
  import { appearance } from '$lib/appearance.svelte'
  import { drafts } from '$lib/drafts.svelte'
  import { layout } from '$lib/layout.svelte'
  import { profile } from '$lib/profile.svelte'
  import { router, type Page } from '$lib/router.svelte'
  import { runs } from '$lib/runs.svelte'
  import { cn } from '$lib/utils'
  import Bubbles from './components/Bubbles.svelte'
  import KeyboardShortcuts from './components/KeyboardShortcuts.svelte'
  import LoginForm from './components/LoginForm.svelte'
  import LoginWarning from './components/LoginWarning.svelte'
  import PluginUpdateNotice from './components/PluginUpdateNotice.svelte'
  import RunStatus from './components/RunStatus.svelte'
  import ThemeToggle from './components/ThemeToggle.svelte'
  import Tip from './components/Tip.svelte'
  import UpdateNotice from './components/UpdateNotice.svelte'
  import ClaimsPage from './pages/ClaimsPage.svelte'
  import PresetsPage from './pages/PresetsPage.svelte'
  import ReleasesPage from './pages/ReleasesPage.svelte'
  import SettingsPage from './pages/SettingsPage.svelte'
  import SetupPage from './pages/SetupPage.svelte'
  import UploadPage from './pages/UploadPage.svelte'

  let health = $state<Health | null>(null)
  let auth = $state<AuthStatus | null>(null)
  let error = $state('')
  let main = $state<HTMLElement>()

  const NAV: { page: Page; label: string; icon: Component }[] = [
    { page: 'upload', label: 'Upload', icon: UploadIcon },
    { page: 'releases', label: 'Releases', icon: LibraryIcon },
    { page: 'claims', label: 'Claims', icon: FlagIcon },
    { page: 'presets', label: 'Presets', icon: LayersIcon },
    { page: 'settings', label: 'Settings', icon: SettingsIcon },
  ]
  const heading = $derived(NAV.find((item) => item.page === router.page)?.label ?? '')
  // only for who has a site to claim on; looked at again on another page, as it is set up in Settings
  let claims = $state(false)
  const menu = $derived(NAV.filter((item) => item.page !== 'claims' || claims || router.page === 'claims'))
  $effect(() => {
    const { current } = profile
    if (!current || !router.page) return
    api.hasClaims(current).then(
      ({ sites }) => (claims = sites > 0),
      () => (claims = false),
    )
  })
  const unsaved = $derived(drafts.count(profile.current))
  $effect(() => {
    if (profile.current && !profile.info?.setup) void appearance.load(profile.current)
  })

  onMount(async () => {
    try {
      ;[health, auth] = await Promise.all([api.health(), api.authStatus()])
      if (auth.required) return
      await profile.load()
      runs.start()
    } catch (err) {
      error = err instanceof Error ? err.message : String(err)
    }
  })

  // The tab's title follows the run, so a tab in the background shows how far it is and when it asks something.
  $effect(() => {
    const run = runs.current
    if (!run) document.title = `${heading} · NfoForge`
    else if (run.state === 'waiting') document.title = `Question · ${run.title} · NfoForge`
    else {
      const percent = runs.percent === null ? '' : `${Math.floor(runs.percent)}% · `
      document.title = `${percent}${run.title} · NfoForge`
    }
  })

  // On a page change the new page starts at its top, and focus that went with the old page goes to its heading.
  let shown = router.page
  $effect(() => {
    if (router.page === shown) return
    shown = router.page
    void tick().then(() => {
      main?.scrollTo(0, 0)
      if (!document.activeElement || document.activeElement === document.body)
        main?.querySelector<HTMLElement>('h1')?.focus()
    })
  })

  async function logOut() {
    await api.logout()
    location.reload()
  }
</script>

{#snippet profilePicker(width: string)}
  <select
    id="profile-select"
    class={['rounded-md border border-input bg-transparent dark:bg-input/30 px-2 py-1.5', width]}
    value={profile.current}
    onchange={(e) => profile.choose(e.currentTarget.value)}
  >
    {#each profile.info?.profiles ?? [] as name (name)}<option value={name}>{name}</option>{/each}
  </select>
{/snippet}

<ModeWatcher />
<Bubbles />
<Toaster richColors closeButton position="bottom-right" />

{#if error}
  <main class="mx-auto max-w-xl space-y-3 p-6">
    <p class="text-destructive" role="alert">Can't reach the NfoForge server: {error}</p>
    <Button variant="outline" onclick={() => location.reload()}>Try again</Button>
  </main>
{:else if auth?.required}
  <Tooltip.Provider delayDuration={400}>
    <LoginForm />
  </Tooltip.Provider>
{:else if auth && health}
  <Tooltip.Provider delayDuration={400}>
    <div class="flex h-full">
      <!-- a button, not an #main link: the hash is the router's -->
      <button
        type="button"
        class="sr-only rounded-md bg-background px-3 py-2 font-medium shadow ring-2 ring-ring focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50"
        onclick={() => main?.focus()}
      >
        Skip to main content
      </button>
      <header
        class={['flex shrink-0 flex-col overflow-y-auto border-r bg-card', layout.collapsed ? 'w-14' : 'w-56']}
        data-collapsed={layout.collapsed}
        inert={layout.maximized}
      >
        <div class={['flex items-center gap-2.5 py-4', layout.collapsed ? 'justify-center' : 'px-4']}>
          <Tip side="right" class="shrink-0" text={layout.collapsed ? `NfoForge ${health.version}` : undefined}>
            <img src="/favicon.png" alt="" class="size-7" />
          </Tip>
          {#if !layout.collapsed}
            <div class="flex min-w-0 flex-col leading-tight">
              <span class="text-base font-semibold">NfoForge</span>
              <span class="truncate text-xs text-muted-foreground tabular-nums">{health.version}</span>
            </div>
          {/if}
        </div>

        {#if profile.info && profile.current && !layout.collapsed}
          <div class="mb-3 px-3">
            {#if profile.info.profiles.length > 1}
              <label for="profile-select" class="mb-1 block text-xs text-muted-foreground">Profile</label>
              {@render profilePicker('w-full')}
            {:else}
              <p class="px-1 text-xs text-muted-foreground">Profile: {profile.current}</p>
            {/if}
          </div>
        {/if}

        {#if profile.current}
          <UpdateNotice profile={profile.current} compact={layout.collapsed} />
          <PluginUpdateNotice profile={profile.current} compact={layout.collapsed} />
        {/if}

        <nav aria-label="Pages">
          <ul class="flex flex-col gap-0.5 px-2">
            {#each menu as item (item.page)}
              {const active = $derived(router.page === item.page)}
              {const dot = $derived(item.page === 'settings' && unsaved > 0)}
              <li>
                <Tip side="right" class="grid" text={layout.collapsed ? item.label : undefined}>
                  <a
                    href={router.href(item.page)}
                    class={cn(
                      buttonVariants({ variant: 'ghost' }),
                      'relative gap-3',
                      layout.collapsed ? 'justify-center px-0' : 'justify-start px-3',
                      active
                        ? 'bg-primary/15 font-semibold text-foreground hover:bg-primary/20 [&_svg]:text-primary'
                        : 'text-muted-foreground',
                    )}
                    aria-current={active ? 'page' : undefined}
                    aria-label={layout.collapsed ? item.label : undefined}
                  >
                    <item.icon class="size-[18px]" />
                    {#if !layout.collapsed}{item.label}{/if}
                    {#if dot}
                      <span
                        class={[
                          'size-2 rounded-full bg-primary',
                          layout.collapsed ? 'absolute top-1 right-1' : 'ml-auto',
                        ]}
                      ></span>
                      <span class="sr-only">, unsaved changes</span>
                    {/if}
                  </a>
                </Tip>
              </li>
            {/each}
          </ul>
        </nav>

        <div class={['mt-auto flex flex-col gap-0.5 px-2 py-2', layout.collapsed && 'items-center']}>
          <KeyboardShortcuts compact={layout.collapsed} />
          <Tip side="right" class="grid" text={layout.collapsed ? 'Help' : undefined}>
            <Button
              variant="ghost"
              size={layout.collapsed ? 'icon' : 'default'}
              class={['text-muted-foreground', !layout.collapsed && 'justify-start gap-3 px-3']}
              aria-label="Help, in a new tab"
              href="https://jesterr0.github.io/NfoForge/"
              target="_blank"
              rel="noopener noreferrer"
            >
              <CircleHelpIcon />{#if !layout.collapsed}Help{/if}
            </Button>
          </Tip>
          <ThemeToggle compact={layout.collapsed} />
          {#if auth.logged_in}
            <Tip side="right" class="grid" text={layout.collapsed ? 'Log out' : undefined}>
              <Button
                variant="ghost"
                size={layout.collapsed ? 'icon' : 'default'}
                class={['text-muted-foreground', !layout.collapsed && 'justify-start gap-3 px-3']}
                aria-label="Log out"
                onclick={logOut}
              >
                <LogOutIcon />{#if !layout.collapsed}Log out{/if}
              </Button>
            </Tip>
          {/if}
          {#if !layout.narrow}
            <Tip side="right" class="grid" text={layout.collapsed ? 'Expand the menu' : undefined}>
              <Button
                variant="ghost"
                size={layout.collapsed ? 'icon' : 'default'}
                class={['text-muted-foreground', !layout.collapsed && 'justify-start gap-3 px-3']}
                aria-label={layout.collapsed ? 'Expand the menu' : 'Collapse the menu'}
                onclick={() => layout.toggle()}
              >
                {#if layout.collapsed}<PanelLeftOpenIcon />{:else}<PanelLeftCloseIcon />Collapse{/if}
              </Button>
            </Tip>
          {/if}
        </div>
        <RunStatus compact={layout.collapsed} />
      </header>

      <main
        bind:this={main}
        tabindex="-1"
        class="relative min-w-0 flex-1 overflow-y-auto outline-none scroll-pb-(--pinned-bottom) sm:scroll-pt-(--pinned-top)"
      >
        <!-- every page fills the window; only a very wide one leaves space, the same on both sides -->
        <div class="mx-auto max-w-[100rem] space-y-5 p-4 sm:p-6">
          <div class="flex items-center justify-between gap-4">
            <h1 class="text-xl font-semibold outline-none" tabindex="-1">{heading}</h1>
            {#if layout.collapsed && (profile.info?.profiles.length ?? 0) > 1}
              <div class="flex min-w-0 items-center gap-2">
                <label for="profile-select" class="text-xs text-muted-foreground">Profile</label>
                {@render profilePicker('min-w-0')}
              </div>
            {/if}
          </div>
          <LoginWarning {auth} />
          {#if router.page === 'settings'}
            {#key profile.current}
              <SettingsPage name={profile.current} info={profile.info} bind:auth />
            {/key}
          {:else if profile.error}
            <p class="text-destructive" role="alert">{profile.error}</p>
          {:else if !profile.info}
            <p class="text-muted-foreground" role="status">Loading…</p>
          {:else if profile.info.setup || !profile.current}
            <SetupPage info={profile.info} onready={() => profile.load()} />
          {:else}
            {#key profile.current}
              {#if router.page === 'upload'}
                <UploadPage name={profile.current} />
              {:else if router.page === 'releases'}
                <ReleasesPage name={profile.current} />
              {:else if router.page === 'claims'}
                <ClaimsPage name={profile.current} />
              {:else if router.page === 'presets'}
                <PresetsPage name={profile.current} />
              {/if}
            {/key}
          {/if}
        </div>
      </main>
    </div>
  </Tooltip.Provider>
{/if}
