import { api } from './api'

/** Waits for a NfoForge other than the one that `started`, and loads its page. False when none came. */
export async function comesBack(started: string, seconds = 60): Promise<boolean> {
  for (let tries = 0; tries < seconds; tries++) {
    await new Promise((done) => setTimeout(done, 1000))
    const now = await api.health().catch(() => null)
    if (now && now.started !== started) {
      location.reload()
      return true
    }
  }
  return false
}
