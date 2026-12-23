// The run going on in the server, for every page: the side menu shows it, the tab's title follows it, and a question or
// an ending while another page is open says so. The Upload page follows its run in full on its own stream.
import { toast } from 'svelte-sonner'
import { api, type RunList } from './api'
import { router } from './router.svelte'

type RunSummary = RunList['runs'][number]

/** Where a run is shown: an upload on its release's own page, any other on the Upload page. */
export const runHref = (run: Pick<RunSummary, 'id' | 'draft'>) =>
  run.draft ? router.href('releases', run.draft) : router.href('upload', run.id)

class RunsState {
  current = $state<RunSummary | null>(null)
  connected = $state(true)
  /** The run a page is showing in full, which needs no message about it. */
  watched: string | null = null
  #timer: ReturnType<typeof setTimeout> | undefined
  #started = false
  #ended: Set<string> | null = null

  percent = $derived.by(() => {
    const p = this.current?.progress
    if (!p) return null
    return p.current !== null && p.total ? (100 * p.current) / p.total : p.percent
  })

  start(): void {
    if (this.#started) return
    this.#started = true
    void this.refresh()
  }

  async refresh(): Promise<void> {
    clearTimeout(this.#timer)
    try {
      const list = await api.runs()
      this.connected = true
      this.#take(list)
    } catch {
      this.connected = false
    }
    clearTimeout(this.#timer)
    this.#timer = setTimeout(() => void this.refresh(), this.current || !this.connected ? 2000 : 8000)
  }

  #take(list: RunList): void {
    const before = this.current
    const now = list.runs.find((run) => run.id === list.current) ?? null
    this.current = now
    // told by id rather than by the run watched last: a short one can start and end between two looks
    const told = this.#ended
    this.#ended = new Set(list.runs.filter((run) => run.outcome).map((run) => run.id))
    if (!told || router.page === 'upload') return // from before this page was opened, or it shows there
    const open = (run: RunSummary) => ({ label: 'Open', onClick: () => (location.hash = runHref(run)) })
    if (now?.state === 'waiting' && now.id !== this.watched && (before?.id !== now.id || before.state !== 'waiting')) {
      toast.info(`${now.title} has a question`, { action: open(now), duration: 15000 })
    }
    for (const run of list.runs) {
      if (!run.outcome || told.has(run.id) || run.id === this.watched) continue
      if (run.outcome.state === 'complete') toast.success(`${run.title} finished`, { action: open(run) })
      else if (run.outcome.state === 'failed')
        toast.error(`${run.title} failed`, { action: open(run), duration: 15000 })
    }
  }
}

export const runs = new RunsState()
