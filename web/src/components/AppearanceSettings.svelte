<script lang="ts">
  // How the page looks, saved in the profile. Every choice shows at once.
  import { mode } from 'mode-watcher'
  import type { Snippet } from 'svelte'
  import { Button } from '$lib/components/ui/button'
  import { appearance, CORNERS, DENSITIES, PALETTES } from '$lib/appearance.svelte'
  import { profile } from '$lib/profile.svelte'
  import SettingsCard from './SettingsCard.svelte'

  const MODES = [
    { id: 'light', label: 'Light' },
    { id: 'dark', label: 'Dark' },
    { id: 'system', label: 'As the system' },
  ] as const

  const look = $derived(appearance.look)
  const shade = $derived(mode.current === 'dark' ? 'dark' : 'light')
  const accent = $derived(look.accent ?? PALETTES.find((palette) => palette.id === look.palette)![shade][2])
</script>

{#snippet choices<T extends { id: string; label: string }>(
  title: string,
  name: string,
  items: readonly T[],
  current: string,
  pick: (item: T) => void,
  picture?: Snippet<[T]>,
)}
  <fieldset>
    <legend class="mb-2 text-sm font-medium">{title}</legend>
    <div class="flex flex-wrap gap-2">
      {#each items as item (item.id)}
        <label
          class="flex min-w-28 cursor-pointer items-center justify-center gap-2 rounded-md border px-3 py-2 hover:bg-accent has-checked:border-primary has-checked:bg-primary/10 has-checked:font-medium has-focus-visible:ring-2 has-focus-visible:ring-ring"
        >
          <input
            type="radio"
            class="sr-only"
            {name}
            value={item.id}
            checked={current === item.id}
            onchange={() => pick(item)}
          />
          {@render picture?.(item)}
          {item.label}
        </label>
      {/each}
    </div>
  </fieldset>
{/snippet}

{#snippet corner(item: (typeof CORNERS)[number])}
  <span
    class="size-5 shrink-0 border-t-2 border-l-2 border-primary"
    style:border-top-left-radius="{item.rem}rem"
    aria-hidden="true"
  ></span>
{/snippet}

{#snippet reset()}
  <Button variant="outline" size="sm" disabled={appearance.plain} onclick={() => appearance.reset()}>Reset</Button>
{/snippet}

<SettingsCard
  title="Appearance"
  note={profile.current ? `Saved in the profile ${profile.current} as you pick.` : 'Changed as you pick.'}
  actions={reset}
>
  <div class="space-y-6">
    {@render choices('Theme', 'look-mode', MODES, look.mode, (item) => appearance.set({ mode: item.id }))}

    <fieldset>
      <legend class="mb-2 text-sm font-medium">Colors</legend>
      <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {#each PALETTES as palette (palette.id)}
          {const [background, surface, primary] = $derived(palette[shade])}
          <label
            class="flex cursor-pointer flex-col gap-1 rounded-lg border p-3 hover:bg-accent has-checked:border-primary has-checked:bg-primary/10 has-focus-visible:ring-2 has-focus-visible:ring-ring"
          >
            <span class="flex items-center gap-2 font-medium">
              <input
                type="radio"
                class="accent-primary"
                name="look-palette"
                value={palette.id}
                checked={look.palette === palette.id}
                onchange={() => appearance.set({ palette: palette.id })}
              />
              {palette.label}
            </span>
            <span class="pb-2 text-xs text-muted-foreground">{palette.description}</span>
            <span
              class="mt-auto flex items-center gap-2 rounded-md border p-2"
              style:background-color={background}
              aria-hidden="true"
            >
              <span class="h-5 flex-1 rounded-sm" style:background-color={surface}></span>
              <span class="h-5 w-8 rounded-sm" style:background-color={primary}></span>
            </span>
          </label>
        {/each}
      </div>
    </fieldset>

    <div class="space-y-2">
      <label for="look-accent" class="block text-sm font-medium">Accent color</label>
      <div class="flex flex-wrap items-center gap-3">
        <input
          id="look-accent"
          type="color"
          class="h-9 w-14 cursor-pointer rounded-md border bg-transparent p-1"
          value={accent}
          aria-describedby="look-accent-help"
          oninput={(e) => appearance.show({ accent: e.currentTarget.value })}
          onchange={(e) => appearance.set({ accent: e.currentTarget.value })}
        />
        <p id="look-accent-help" class="text-sm text-muted-foreground">
          {look.accent ? `Your own, ${look.accent}, with every color set.` : 'The one of the colors above.'}
        </p>
        {#if look.accent}
          <Button variant="ghost" size="sm" onclick={() => appearance.set({ accent: null })}>Use theirs</Button>
        {/if}
      </div>
    </div>

    <label class="flex items-start gap-2">
      <input
        type="checkbox"
        class="mt-0.5 size-4 accent-primary"
        checked={look.black}
        aria-describedby="look-black-help"
        onchange={(e) => appearance.set({ black: e.currentTarget.checked })}
      />
      <span>
        Pure black in the dark theme
        <span id="look-black-help" class="block text-xs text-muted-foreground">Made for OLED screens.</span>
      </span>
    </label>

    {@render choices('Size', 'look-density', DENSITIES, look.density, (item) => appearance.set({ density: item.id }))}
    {@render choices(
      'Corners',
      'look-corners',
      CORNERS,
      look.corners,
      (item) => appearance.set({ corners: item.id }),
      corner,
    )}
  </div>
</SettingsCard>
