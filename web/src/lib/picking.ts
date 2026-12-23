// What the file browser shows of a folder, and how its boxes are ticked.
import type { BrowseEntry } from './api'

export type SortKey = 'name' | 'modified' | 'size'
export type Sort = { key: SortKey; desc: boolean }

/** Every word of the filter has to be somewhere in the name: "s01 mkv" keeps Show.S01E01.mkv. */
export function filterEntries(entries: BrowseEntry[], filter: string): BrowseEntry[] {
  const words = filter.toLocaleLowerCase().split(/\s+/).filter(Boolean)
  return entries.filter((entry) => {
    const name = entry.name.toLocaleLowerCase()
    return words.every((word) => name.includes(word))
  })
}

// E2 before E10, ignoring case
const names = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' })

/** A sorted copy, folders first. What has no size or date goes by name. */
export function sortEntries(entries: BrowseEntry[], { key, desc }: Sort): BrowseEntry[] {
  const sign = desc ? -1 : 1
  return [...entries].sort((a, b) => {
    if (a.dir !== b.dir) return a.dir ? -1 : 1
    if (key === 'name') return names.compare(a.name, b.name) * sign
    return ((a[key] ?? 0) - (b[key] ?? 0)) * sign || names.compare(a.name, b.name)
  })
}

/** Ticks or unticks paths. The ticked ones keep the order they were ticked in. */
export function setPicked(picked: string[], paths: string[], on: boolean): string[] {
  if (on) return [...new Set([...picked, ...paths])]
  const drop = new Set(paths)
  return picked.filter((path) => !drop.has(path))
}

/** The paths between two, as shown, whichever comes first; the last alone when the first is not shown. */
export function between(shown: string[], from: string | null, to: string): string[] {
  const a = from === null ? -1 : shown.indexOf(from)
  const b = shown.indexOf(to)
  return a < 0 || b < 0 ? [to] : shown.slice(Math.min(a, b), Math.max(a, b) + 1)
}
