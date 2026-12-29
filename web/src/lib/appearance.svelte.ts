// How the page looks: light or dark, a palette, an accent of one's own, how dense it is, how round its corners are. Saved
// in the profile. This browser keeps a copy, put on <html> by main.ts before the page is drawn, which the login page has
// too. The palettes are in app.css as `:root[data-palette='<id>']` (data-theme is mode-watcher's, which clears it); the
// swatches here only draw their cards.
import { setMode, userPrefersMode } from 'mode-watcher'
import { toast } from 'svelte-sonner'
import { api } from './api'
import { profile } from './profile.svelte'

type Swatches = readonly [background: string, surface: string, primary: string]

export const PALETTES = [
  {
    id: 'forge',
    label: 'Forge',
    description: 'Orange on warm gray. How NfoForge comes.',
    light: ['#f1efed', '#ffffff', '#a84c08'],
    dark: ['#121214', '#1c1c20', '#f59e0b'],
  },
  {
    id: 'gold',
    label: 'Gold',
    description: 'A muted gold on warm gray.',
    light: ['#f5f5f4', '#ffffff', '#7d6237'],
    dark: ['#121214', '#1a1a1d', '#c9a876'],
  },
  {
    id: 'indigo',
    label: 'Indigo',
    description: 'Indigo on blue-gray.',
    light: ['#eef1f8', '#ffffff', '#4f46e5'],
    dark: ['#0f1220', '#171b2e', '#818cf8'],
  },
  {
    id: 'ocean',
    label: 'Ocean',
    description: 'Blue on a hint of blue.',
    light: ['#edf5fa', '#ffffff', '#0369a1'],
    dark: ['#0a1520', '#112030', '#38bdf8'],
  },
  {
    id: 'forest',
    label: 'Forest',
    description: 'Green on a hint of green.',
    light: ['#eff5ef', '#ffffff', '#15743a'],
    dark: ['#0d1510', '#142019', '#4ade80'],
  },
  {
    id: 'ember',
    label: 'Ember',
    description: 'Red-orange on peach.',
    light: ['#fbf3ec', '#ffffff', '#b93c0a'],
    dark: ['#1a110d', '#241812', '#fb923c'],
  },
  {
    id: 'rose',
    label: 'Rose',
    description: 'Crimson on a hint of pink.',
    light: ['#fbf0f3', '#ffffff', '#be123c'],
    dark: ['#1a0f13', '#241519', '#fb7185'],
  },
  {
    id: 'slate',
    label: 'Slate',
    description: 'Gray-blue all over, for the least color.',
    light: ['#eef1f5', '#ffffff', '#334155'],
    dark: ['#0f1217', '#171b22', '#cbd5e1'],
  },
] as const satisfies readonly { id: string; label: string; description: string; light: Swatches; dark: Swatches }[]

export const DENSITIES = [
  { id: 'compact', label: 'Compact', scale: 0.9 },
  { id: 'default', label: 'Default', scale: 1 },
  { id: 'comfortable', label: 'Comfortable', scale: 1.1 },
] as const

export const CORNERS = [
  { id: 'sharp', label: 'Sharp', rem: 0.2 },
  { id: 'default', label: 'Default', rem: 0.5 },
  { id: 'round', label: 'Round', rem: 0.8 },
  { id: 'softest', label: 'Softest', rem: 1.1 },
] as const

export type Look = {
  mode: 'light' | 'dark' | 'system'
  palette: (typeof PALETTES)[number]['id']
  density: (typeof DENSITIES)[number]['id']
  corners: (typeof CORNERS)[number]['id']
  /** `#rrggbb`, or null for the palette's own. */
  accent: string | null
  /** Black surfaces in the dark theme. */
  black: boolean
}

const KEY = 'nfoforge.appearance'
/** Set once this browser's look is a profile's. Until then it is one chosen before profiles kept it. */
const IN_PROFILE = 'nfoforge.appearanceInProfile'
const PLAIN: Look = {
  mode: 'system',
  palette: 'forge',
  density: 'default',
  corners: 'default',
  accent: null,
  black: false,
}

type Stored = Partial<Record<keyof Look, unknown>>

function local(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

function keep(key: string, value: string): void {
  try {
    localStorage.setItem(key, value)
  } catch {
    /* storage blocked: the profile has it, and only the first moment looks plain */
  }
}

function copy(): Stored {
  try {
    // the mode is in mode-watcher's own storage
    return { ...JSON.parse(local(KEY) ?? '{}'), mode: userPrefersMode.current }
  } catch {
    return {}
  }
}

/** What was stored, with whatever is not a choice (any more) as it comes. */
function known(stored: Stored): Look {
  const one = <T extends { id: string }>(of: readonly T[], id: unknown): T['id'] =>
    of.find((item) => item.id === id)?.id ?? 'default'
  return {
    mode: stored.mode === 'light' || stored.mode === 'dark' ? stored.mode : 'system',
    palette: PALETTES.find((palette) => palette.id === stored.palette)?.id ?? PLAIN.palette,
    density: one(DENSITIES, stored.density),
    corners: one(CORNERS, stored.corners),
    accent: typeof stored.accent === 'string' && /^#[0-9a-f]{6}$/i.test(stored.accent) ? stored.accent : null,
    black: stored.black === true,
  }
}

/** Black or white, whichever is easier to read on `hex`. */
function textOn(hex: string): string {
  const [r, g, b] = [1, 3, 5].map((at) => {
    const part = parseInt(hex.slice(at, at + 2), 16) / 255
    return part <= 0.03928 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4
  })
  const light = 0.2126 * r + 0.7152 * g + 0.0722 * b
  return (light + 0.05) / 0.05 > 1.05 / (light + 0.05) ? '#000000' : '#ffffff'
}

class Appearance {
  #look = $state<Look>(known(copy()))
  /** Goes up when a profile's file was changed here. */
  saved = $state(0)
  /** One read from the server before the last change here is out of date. */
  #changes = 0
  #saving = Promise.resolve()

  get look(): Readonly<Look> {
    return this.#look
  }

  get plain(): boolean {
    return (Object.keys(PLAIN) as (keyof Look)[]).every((key) => this.#look[key] === PLAIN[key])
  }

  /** Changes how the page looks, without saving it. */
  show(changes: Stored): void {
    this.#look = known({ ...this.#look, ...changes })
    keep(KEY, JSON.stringify(this.#look))
    setMode(this.#look.mode)
    this.apply()
  }

  set(changes: Partial<Look>): void {
    this.#changes++
    this.show(changes)
    // none on the login page, or before NfoForge is set up: this browser keeps it until there is one
    if (profile.current && !profile.info?.setup) this.#save(profile.current)
  }

  /** Shows the look of the profile `name`; without one of its own, the plain one. */
  async load(name: string): Promise<void> {
    const changes = this.#changes
    let look: Stored | null
    try {
      look = (await api.appearance(name)).look
    } catch {
      return // this browser's copy stays
    }
    if (changes !== this.#changes || name !== profile.current) return
    if (!look && !this.plain && !local(IN_PROFILE)) return this.#save(name)
    this.show({ ...PLAIN, ...look })
    keep(IN_PROFILE, '1')
  }

  /** One after the other, so that the last one stays. */
  #save(name: string): void {
    const look = $state.snapshot(this.#look)
    this.#saving = this.#saving.then(async () => {
      try {
        await api.saveAppearance(name, look)
        keep(IN_PROFILE, '1')
        this.saved++
      } catch (err) {
        toast.error('The look was not saved in the profile', {
          description: err instanceof Error ? err.message : String(err),
        })
      }
    })
  }

  reset(): void {
    this.set(PLAIN)
  }

  apply(): void {
    const { palette, density, corners, accent, black } = this.#look
    const root = document.documentElement
    root.dataset.palette = palette
    root.toggleAttribute('data-black', black)
    const set = (name: string, value: string | null) =>
      value === null ? root.style.removeProperty(name) : root.style.setProperty(name, value)
    // every size and gap is in rem, so the whole page follows
    set('font-size', density === 'default' ? null : `${DENSITIES.find((d) => d.id === density)!.scale * 100}%`)
    set('--radius', corners === 'default' ? null : `${CORNERS.find((c) => c.id === corners)!.rem}rem`)
    set('--primary', accent)
    set('--ring', accent)
    set('--primary-foreground', accent && textOn(accent))
  }
}

export const appearance = new Appearance()
