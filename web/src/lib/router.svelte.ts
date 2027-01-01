// Hash routes: #/upload, #/upload/<run id>, #/releases, #/releases/<job id>, #/claims, #/presets, #/settings,
// #/settings/<section>.
import { toast } from 'svelte-sonner'

export type Page = 'upload' | 'releases' | 'claims' | 'presets' | 'settings'

export const PAGES: Page[] = ['upload', 'releases', 'claims', 'presets', 'settings']

// pages that moved, so an old bookmark still lands somewhere sensible
const MOVED: Record<string, [Page, string | null]> = {
  jobs: ['releases', null],
  search: ['upload', null],
  profile: ['settings', 'check'],
  trackers: ['settings', 'tracker'],
  plugins: ['settings', 'plugins'],
}

class Router {
  page = $state<Page>('upload')
  /** What follows the page: a run, a job or a settings section. */
  id = $state<string | null>(null)

  constructor() {
    this.#read()
    window.addEventListener('hashchange', () => this.#read())
  }

  #read(): void {
    const [, page, id] = location.hash.replace(/^#/, '').split('/')
    let decoded: string | null = null
    try {
      decoded = id ? decodeURIComponent(id) : null
    } catch {
      /* malformed route */
    }
    if (page in MOVED) {
      const [to, section] = MOVED[page]
      history.replaceState(null, '', this.href(to, section ?? decoded))
      this.page = to
      this.id = section ?? (page === 'jobs' ? decoded : null)
      return
    }
    this.page = PAGES.includes(page as Page) ? (page as Page) : 'upload'
    this.id = this.page === page ? decoded : null
  }

  get runId(): string | null {
    return this.page === 'upload' ? this.id : null
  }

  get jobId(): string | null {
    return this.page === 'releases' ? this.id : null
  }

  href(page: Page, id: string | null = null): string {
    return `#/${page}${id ? `/${encodeURIComponent(id)}` : ''}`
  }

  go(page: Page, id: string | null = null): void {
    location.hash = this.href(page, id)
  }

  /** What the address names is not there any more: on to `page`, saying why. Back does not lead to it again. */
  gone(page: Page, why: string): void {
    history.replaceState(null, '', this.href(page))
    this.#read()
    toast.info(why, { id: 'gone' })
  }
}

export const router = new Router()
