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

/** Templates being edited and not saved, by name: they are files of their own, shared by every profile. */
class TemplateDrafts {
  #texts = $state<Record<string, string>>({})

  get(name: string): string | undefined {
    return this.#texts[name]
  }

  set(name: string, text: string): void {
    this.#texts[name] = text
  }

  rename(name: string, to: string): void {
    const text = this.#texts[name]
    this.drop(name)
    if (text !== undefined) this.set(to, text)
  }

  drop(name: string): void {
    delete this.#texts[name]
  }

  get any(): boolean {
    return Object.keys(this.#texts).length > 0
  }
}

export const drafts = new Drafts()
export const templateDrafts = new TemplateDrafts()
