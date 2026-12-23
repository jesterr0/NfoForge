// The side menu's width: collapsed to icons by choice (remembered in this browser), or because the window is narrow.
const KEY = 'nfoforge.navCollapsed'

class Layout {
  #chosen = $state(localStorage.getItem(KEY) === '1')
  narrow = $state(false)
  /** A part of the page has the whole window; what is behind it is inert. */
  maximized = $state(false)

  constructor() {
    const query = window.matchMedia('(width < 64rem)') // the same edge as Tailwind's lg
    this.narrow = query.matches
    query.addEventListener('change', (e) => (this.narrow = e.matches))
  }

  get collapsed(): boolean {
    return this.narrow || this.#chosen
  }

  toggle(): void {
    this.#chosen = !this.#chosen
    localStorage.setItem(KEY, this.#chosen ? '1' : '0')
  }
}

export const layout = new Layout()
