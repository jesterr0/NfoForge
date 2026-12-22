// The trackers ticked or unticked by hand for a release, kept in this browser so they outlast a reload. The others follow
// the duplicate check.
import type { DraftTracker } from './api'

/** A tick set by hand, and what the duplicate check said of the tracker then. */
type Tick = { on: boolean; saw: string }
export type Ticks = Record<string, Tick>
export type Judged = Pick<DraftTracker, 'name' | 'problem' | 'dupes'>

/** What a tick was set over: once something else is found, it has to be set again. */
const seen = (tracker: Judged) => JSON.stringify([tracker.problem, tracker.dupes.map((dupe) => dupe.name).sort()])
const key = (profile: string, id: string) => `nfoforge.ticks.${profile}.${id}`

export const tick = (tracker: Judged, on: boolean): Tick => ({ on, saw: seen(tracker) })

export function isTicked(ticks: Ticks, tracker: Judged, approved: string[] | null): boolean {
  const set = ticks[tracker.name]
  if (set?.saw === seen(tracker)) return set.on
  return approved?.includes(tracker.name) ?? !tracker.problem
}

export function savedTicks(profile: string, id: string): Ticks {
  try {
    return JSON.parse(localStorage.getItem(key(profile, id)) ?? '{}') ?? {}
  } catch {
    return {}
  }
}

export function saveTicks(profile: string, id: string, ticks: Ticks): void {
  try {
    localStorage.setItem(key(profile, id), JSON.stringify(ticks))
  } catch {
    // no storage: they last as long as the page does
  }
}

export function forgetTicks(profile: string, id: string): void {
  try {
    localStorage.removeItem(key(profile, id))
  } catch {
    // there was none
  }
}
