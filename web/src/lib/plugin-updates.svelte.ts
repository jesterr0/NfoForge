// The plugins that have an update, for the side menu's notice.
import { api } from './api'

class PluginUpdates {
  names = $state<string[]>([])
  /** The notice was clicked: the Plugins page opens on what is available. */
  wanted = $state(false)

  /** The server reads the repositories at most once a day, however often it is asked. */
  async look(profile: string): Promise<void> {
    // the page works as well without knowing
    const found = await api.pluginUpdates(profile).catch(() => null)
    if (found) this.names = found.map((plugin) => plugin.name)
  }
}

export const pluginUpdates = new PluginUpdates()
