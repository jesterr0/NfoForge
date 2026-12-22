import { api, type Examples } from './api'

/** What the name settings make of the example release, kept up to date with changes not saved yet. */
export class ExampleNames {
  found = $state<Examples | null>(null)
  /** Why there is no example of the settings as they are: usually one still being typed. */
  error = $state('')
  #asked = 0

  /** Ask once typing pauses; the last example stays until then. Returns what cancels it: made for an effect. */
  ask(profile: string, changes: Record<string, unknown>, title?: string): () => void {
    const turn = ++this.#asked
    const timer = setTimeout(
      () =>
        api.examples(profile, changes, title).then(
          (found) => {
            if (turn !== this.#asked) return
            this.found = found
            this.error = ''
          },
          (err) => {
            if (turn === this.#asked) this.error = err instanceof Error ? err.message : String(err)
          },
        ),
      this.found ? 500 : 0,
    )
    return () => clearTimeout(timer)
  }
}
