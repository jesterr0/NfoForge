// What was changed and not saved yet. Kept here rather than on the page, so opening another page does not lose it, and in
// this browser, so neither does closing the tab. Passwords and keys are the exception: they are never stored.

function restore<T>(key: string, empty: T): T {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(key) ?? 'null')
    return stored && typeof stored === 'object' ? (stored as T) : empty
  } catch {
    return empty
  }
}

function store(key: string, value: object): void {
  try {
    if (Object.keys(value).length) localStorage.setItem(key, JSON.stringify(value))
    else localStorage.removeItem(key)
  } catch {
    /* blocked or full: it lasts as long as the page */
  }
}

type Edits = Record<string, unknown>
const SETTINGS = 'nfoforge.unsaved.settings'
const TEMPLATES = 'nfoforge.unsaved.templates'

/** Settings, by profile. */
class Drafts {
  #edits = $state<Record<string, Edits>>(restore(SETTINGS, {}))
  /** The settings that may be stored: one that is not known to be harmless is not. */
  #harmless = $state<Record<string, string[]>>({})

  constructor() {
    for (const [profile, edits] of Object.entries(this.#edits)) this.#harmless[profile] = Object.keys(edits)
    $effect.root(() => {
      $effect(() => {
        const kept = Object.entries(this.#edits).flatMap(([profile, edits]): [string, Edits][] => {
          const harmless = Object.entries(edits).filter(([path]) => this.#harmless[profile]?.includes(path))
          return harmless.length ? [[profile, Object.fromEntries(harmless)]] : []
        })
        store(SETTINGS, Object.fromEntries(kept))
      })
    })
  }

  open(profile: string): void {
    this.#edits[profile] ??= {}
  }

  mayStore(profile: string, paths: string[]): void {
    this.#harmless[profile] = paths
  }

  for(profile: string): Edits {
    return this.#edits[profile] ?? {}
  }

  set(profile: string, edits: Edits): void {
    this.#edits[profile] = edits
  }

  count(profile: string | null): number {
    return profile ? Object.keys(this.for(profile)).length : 0
  }
}

/** Templates, by name: they are files of their own, shared by every profile. Each with the version it was changed from,
 * so that saving it later does not write over what somebody else saved meanwhile. */
class TemplateDrafts {
  #drafts = $state<Record<string, { text: string; version: string }>>(restore(TEMPLATES, {}))

  constructor() {
    $effect.root(() => {
      $effect(() => store(TEMPLATES, $state.snapshot(this.#drafts)))
    })
  }

  get(name: string): string | undefined {
    return this.#drafts[name]?.text
  }

  version(name: string): string | undefined {
    return this.#drafts[name]?.version
  }

  set(name: string, text: string, version: string): void {
    this.#drafts[name] = { text, version: this.#drafts[name]?.version ?? version }
  }

  rename(name: string, to: string): void {
    const draft = this.#drafts[name]
    this.drop(name)
    if (draft) this.#drafts[to] = draft
  }

  drop(name: string): void {
    delete this.#drafts[name]
  }
}

export const drafts = new Drafts()
export const templateDrafts = new TemplateDrafts()
