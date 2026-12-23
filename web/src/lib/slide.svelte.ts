// Ticking a list's rows with the mouse held down, or a range with Shift: the file browser and the Releases page. A row
// has its id as `data-slide`. At the edge of what scrolls, the list goes on by itself for as long as the button is held.
import { between, setPicked } from './picking'

const EDGE = 40

type Rows = {
  /** The rows that can be ticked, as shown. */
  shown: () => string[]
  picked: () => string[]
  set: (picked: string[]) => void
  /** What scrolls the rows, when it is not the page. */
  scroller?: () => HTMLElement
}

export class Slide {
  /** The button is held: no text is to be selected then. */
  active = $state(false)
  /** The row last ticked or moved to: Shift goes from here. */
  anchor: string | null = null
  #drag: { from: string; on: boolean; before: string[] } | null = null
  /** Ticked on the way down already, so its click does nothing. */
  #pressed: string | null = null
  #at = { x: 0, y: 0 }
  #frame = 0
  #rows: Rows

  constructor(rows: Rows) {
    this.#rows = rows
  }

  // only a mouse slides: a finger scrolls
  press = (id: string, e: PointerEvent) => {
    this.#pressed = null
    if (e.pointerType !== 'mouse' || e.button !== 0) return
    this.#pressed = id
    const before = this.#rows.picked()
    const on = !before.includes(id)
    if (e.shiftKey) this.#rows.set(setPicked(before, between(this.#rows.shown(), this.anchor, id), on))
    else {
      this.#drag = { from: id, on, before }
      this.active = true
      this.#at = { x: e.clientX, y: e.clientY }
      this.#rows.set(setPicked(before, [id], on))
      this.#frame = requestAnimationFrame(this.#scroll)
    }
    this.anchor = id
  }

  over = (id: string) => {
    if (!this.#drag || !this.#rows.shown().includes(id)) return
    // from what was ticked before, so sliding back takes rows out again
    const { before, from, on } = this.#drag
    this.#rows.set(setPicked(before, between(this.#rows.shown(), from, id), on))
  }

  move = (e: PointerEvent) => {
    if (!this.#drag) return
    if (e.buttons & 1) this.#at = { x: e.clientX, y: e.clientY }
    else this.end()
  }

  end = () => {
    this.#drag = null
    this.active = false
    cancelAnimationFrame(this.#frame)
  }

  /** Whether this click is of the press that ticked the row. */
  clicked(id: string): boolean {
    const was = this.#pressed === id
    this.#pressed = null
    return was
  }

  /** A key's click is its own. */
  key = () => {
    this.#pressed = null
  }

  toggle(id: string) {
    const picked = this.#rows.picked()
    this.#rows.set(setPicked(picked, [id], !picked.includes(id)))
    this.anchor = id
  }

  #scroll = () => {
    if (!this.#drag) return
    const box = this.#rows.scroller?.()
    const { top, bottom } = box?.getBoundingClientRect() ?? { top: 0, bottom: innerHeight }
    const { x, y } = this.#at
    const past = y < top + EDGE ? y - top - EDGE : y > bottom - EDGE ? y - bottom + EDGE : 0
    if (past) {
      const target = box ?? document.scrollingElement!
      const was = target.scrollTop
      target.scrollTop += Math.max(-24, Math.min(past / 3, 24))
      if (target.scrollTop !== was) {
        // a pinned bar may be over the row
        const id = document
          .elementsFromPoint(x, Math.max(top + EDGE, Math.min(y, bottom - EDGE)))
          .map((under) => under.closest<HTMLElement>('[data-slide]')?.dataset.slide)
          .find((slide) => slide !== undefined)
        if (id !== undefined) this.over(id)
      }
    }
    this.#frame = requestAnimationFrame(this.#scroll)
  }
}
