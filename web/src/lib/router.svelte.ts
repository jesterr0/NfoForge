// Hash routes: #/upload, #/upload/<run id>, #/profile, #/trackers, #/presets, #/plugins, #/jobs, #/jobs/<job id>,
// #/search, #/settings.
export type Page = 'upload' | 'profile' | 'trackers' | 'presets' | 'plugins' | 'jobs' | 'search' | 'settings'

export const PAGES: Page[] = ['upload', 'profile', 'trackers', 'presets', 'plugins', 'jobs', 'search', 'settings']

class Router {
  page = $state<Page>('upload')
  jobId = $state<string | null>(null)
  runId = $state<string | null>(null)

  constructor() {
    this.#read()
    window.addEventListener('hashchange', () => this.#read())
  }

  #read(): void {
    const [, page, id] = location.hash.replace(/^#/, '').split('/')
    this.page = PAGES.includes(page as Page) ? (page as Page) : 'upload'
    let decoded: string | null = null
    try {
      decoded = id ? decodeURIComponent(id) : null
    } catch {
      /* malformed route */
    }
    this.jobId = this.page === 'jobs' ? decoded : null
    this.runId = this.page === 'upload' ? decoded : null
  }

  href(page: Page, id: string | null = null): string {
    return `#/${page}${id ? `/${encodeURIComponent(id)}` : ''}`
  }
}

export const router = new Router()
