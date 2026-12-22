// Hash routes: #/profile, #/trackers, #/presets, #/jobs, #/jobs/<job id>, #/search, #/settings.
export type Page = 'profile' | 'trackers' | 'presets' | 'jobs' | 'search' | 'settings'

export const PAGES: Page[] = ['profile', 'trackers', 'presets', 'jobs', 'search', 'settings']

class Router {
  page = $state<Page>('profile')
  jobId = $state<string | null>(null)

  constructor() {
    this.#read()
    window.addEventListener('hashchange', () => this.#read())
  }

  #read(): void {
    const [, page, id] = location.hash.replace(/^#/, '').split('/')
    this.page = PAGES.includes(page as Page) ? (page as Page) : 'profile'
    let jobId: string | null = null
    try {
      jobId = this.page === 'jobs' && id ? decodeURIComponent(id) : null
    } catch {
      /* malformed route */
    }
    this.jobId = jobId
  }

  href(page: Page, jobId: string | null = null): string {
    return `#/${page}${jobId ? `/${encodeURIComponent(jobId)}` : ''}`
  }
}

export const router = new Router()
