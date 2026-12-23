// The profile every page reads: the one chosen last in this browser, or the only one there is.
import { api, type Profiles } from './api'

const KEY = 'nfoforge.profile'

class ProfileState {
  info = $state<Profiles | null>(null)
  current = $state<string | null>(null)
  error = $state('')

  async load(): Promise<void> {
    try {
      const info = await api.profiles()
      this.info = info
      const saved = localStorage.getItem(KEY)
      this.current = saved && info.profiles.includes(saved) ? saved : (info.default ?? info.profiles[0] ?? null)
    } catch (err) {
      this.error = err instanceof Error ? err.message : String(err)
    }
  }

  choose(name: string): void {
    this.current = name
    localStorage.setItem(KEY, name)
  }
}

export const profile = new ProfileState()
