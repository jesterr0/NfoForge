// How the page looks: a palette, an accent of one's own, how dense it is, how round its corners are. Remembered in this
// browser and put on <html> by main.ts before the page is drawn. Light, dark and system are mode-watcher's. The palettes
// are in app.css as `:root[data-palette='<id>']` (data-theme is mode-watcher's, which clears it); the swatches here only
// draw their cards.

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
  palette: (typeof PALETTES)[number]['id']
  density: (typeof DENSITIES)[number]['id']
  corners: (typeof CORNERS)[number]['id']
  /** `#rrggbb`, or null for the palette's own. */
  accent: string | null
  /** Black surfaces in the dark theme. */
  black: boolean
}

const KEY = 'nfoforge.appearance'
const PLAIN: Look = { palette: 'forge', density: 'default', corners: 'default', accent: null, black: false }

/** What was stored, with whatever is not a choice (any more) as it comes. */
function read(): Look {
  let stored: Partial<Record<keyof Look, unknown>> = {}
  try {
    stored = JSON.parse(localStorage.getItem(KEY) ?? '{}') ?? {}
  } catch {
    /* blocked, or not ours */
  }
  const one = <T extends { id: string }>(of: readonly T[], id: unknown): T['id'] =>
    of.find((item) => item.id === id)?.id ?? 'default'
  return {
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
  #look = $state<Look>(read())

  get look(): Readonly<Look> {
    return this.#look
  }

  get plain(): boolean {
    return (Object.keys(PLAIN) as (keyof Look)[]).every((key) => this.#look[key] === PLAIN[key])
  }

  set(changes: Partial<Look>): void {
    this.#look = { ...this.#look, ...changes }
    try {
      localStorage.setItem(KEY, JSON.stringify(this.#look))
    } catch {
      /* storage blocked: the choice lasts until a reload */
    }
    this.apply()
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
