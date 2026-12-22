// Unsaved settings, by profile. Kept here rather than on the page, so opening another page does not lose them.
class Drafts {
  #edits = $state<Record<string, Record<string, unknown>>>({})

  open(profile: string): void {
    this.#edits[profile] ??= {}
  }

  for(profile: string): Record<string, unknown> {
    return this.#edits[profile] ?? {}
  }

  set(profile: string, edits: Record<string, unknown>): void {
    this.#edits[profile] = edits
  }

  count(profile: string | null): number {
    return profile ? Object.keys(this.for(profile)).length : 0
  }

  get any(): boolean {
    return Object.values(this.#edits).some((edits) => Object.keys(edits).length > 0)
  }
}

export const drafts = new Drafts()
