// One release being worked out (a draft on the server): its parts as they stand, and the changes made to it. A change
// goes to the server at once; the parts it made stale come back over the stream as each is worked out again.
import {
  api,
  ApiError,
  followDraft,
  type DraftChanges,
  type DraftParts,
  type DraftRequest,
  type DraftReviewed,
  type DraftView,
  type EpisodeClaim,
  type EpisodeEdit,
  type PartName,
  type ReleaseOptions,
  type RenameChoices,
  type RunEvent,
  type Tracker,
  type UploadOption,
  type UploadOptionValue,
} from './api'
import { forgetTicks, isTicked, savedTicks, saveTicks, tick, type Judged, type Ticks } from './ticks'

const PARTS: PartName[] = ['input', 'match', 'episodes', 'names', 'trackers', 'notes', 'screenshots', 'review']

const words = (err: unknown) => (err instanceof Error ? err.message : String(err))

export class Release {
  view = $state.raw() as DraftView
  parts = $state.raw() as DraftParts
  events = $state.raw<RunEvent[]>([])
  options = $state.raw<ReleaseOptions | null>(null)
  /** The profile's trackers. */
  trackers = $state.raw<Tracker[]>([])
  /** The stream broke and is being opened again. */
  lost = $state(false)
  /** What the server said about the last change it did not take. */
  error = $state('')
  /** Changes on their way to the server. */
  saving = $state(0)
  /** Text typed and not sent yet, by field. */
  typing = $state<Record<string, boolean>>({})
  /** The part whose question was answered last. */
  answered = $state<PartName | null>(null)
  #ticks = $state<Ticks>({})

  #queue: Promise<unknown> = Promise.resolve()
  #stop: () => void
  #closed = false

  constructor(
    readonly profile: string,
    view: DraftView,
    /** It was deleted elsewhere, or is no draft any more. */
    readonly ongone: () => void,
  ) {
    this.view = view
    this.parts = view.parts as DraftParts
    this.events = view.events
    this.#ticks = savedTicks(profile, view.id)
    this.#stop = followDraft(
      profile,
      view.id,
      view.seq,
      (next) => {
        this.lost = false
        this.#take(next)
      },
      () => (this.lost = true),
      ongone,
    )
    void this.loadOptions()
  }

  close(): void {
    this.#closed = true
    this.#stop()
  }

  get id(): string {
    return this.view.id
  }

  get request(): DraftRequest {
    return this.view.request
  }

  get unsent(): boolean {
    return this.saving > 0 || Object.values(this.typing).some(Boolean)
  }

  reviewed = $derived<DraftReviewed[]>(this.parts?.review.details.trackers ?? [])
  /** The trackers it goes to when Upload is pressed. */
  going = $derived(this.reviewed.filter((tracker) => this.selected(tracker)))
  ready = $derived(Boolean(this.view?.ready) && !this.saving && this.going.length > 0)
  /** What the files are called once it is uploaded, one per episode of a pack. */
  outputNames = $derived.by(() => {
    const names = this.parts?.names.details.names ?? []
    if (names.length) return names
    // not renamed: as they are
    return (this.parts?.input.details.files ?? []).map((file) => file.split(/[\\/]/).at(-1)!)
  })
  /** The trackers that would go without screenshots though there are some, and nobody chose that. */
  homeless = $derived.by(() => {
    const shots = this.parts?.screenshots.details
    if (!shots?.enabled || !this.parts.screenshots.details.images?.length) return []
    const hosts = this.parts.review.details.hosts ?? {}
    return (this.parts.trackers.details.trackers ?? []).filter(
      (tracker) => hosts[tracker.name] === 'Disabled' && !this.request.tracker_hosts[tracker.name],
    )
  })
  series = $derived(Boolean(this.parts?.episodes.details.series))
  /** Its rows under Trackers. One taken off goes at once, not when the rest was checked again. */
  rows = $derived(
    (this.parts?.trackers.details.trackers ?? []).filter(
      (row) => !this.trackers.length || this.asked.some((tracker) => tracker.code === row.code),
    ),
  )
  /** The files whose episode is worth a second look. With no list to hold them against, "not listed" says nothing. */
  oddEpisodes = $derived.by(() => {
    const { files = [], orders = [] } = this.parts?.episodes.details ?? {}
    return files.filter((file) => file.problem && (orders.length || file.problem !== 'unlisted'))
  })
  /** The trackers to look at: they may have it already, or get no screenshots. */
  odd = $derived(this.rows.filter((row) => row.problem || this.homeless.some((one) => one.name === row.name)))
  /** The IDs trackers want that nothing gave. A person may still find them. */
  missingIds = $derived.by((): ('IMDb' | 'TVDB')[] => {
    const match = this.parts?.match
    if (match?.state !== 'ready' || this.view?.archive) return []
    return [
      ...(match.details.imdb_id ? [] : (['IMDb'] as const)),
      ...(this.series && !match.details.tvdb_id ? (['TVDB'] as const) : []),
    ]
  })
  /** A film whose file name has another year than TMDB, until a person says which is used. A series' file may well have
   * its season's. */
  yearDiffers = $derived.by(() => {
    const match = this.parts?.match
    if (match?.state !== 'ready' || this.view?.archive || this.series || this.view?.request.year) return false
    const { file_year, tmdb_year } = match.details
    return Boolean(file_year && tmdb_year && file_year !== tmdb_year)
  })
  /** What there is to look at about the title itself. */
  oddMatch = $derived(this.missingIds.length + Number(this.yearDiffers))
  /** How much there is to look at in each section. None of it holds the upload up. */
  toCheck = $derived({
    release: this.oddMatch + this.oddEpisodes.length + (this.parts?.episodes.details.notes?.length ?? 0),
    presentation: this.view?.archive ? 0 : (this.parts?.names.details.notes?.length ?? 0),
    trackers: this.odd.length,
  })

  /** The trackers it is to go to. The request names them by code, label or name, as whoever started it did. */
  asked = $derived.by(() => {
    const rows = this.parts?.trackers.details.trackers ?? []
    const named = new Set((this.view?.request.trackers ?? []).map((given) => given.toLowerCase()))
    return this.trackers.filter((tracker) =>
      [tracker.code, tracker.name, tracker.key, rows.find((row) => row.code === tracker.code)?.name].some(
        (known) => known && named.has(known.toLowerCase()),
      ),
    )
  })

  selected(tracker: Judged): boolean {
    return isTicked(this.#ticks, tracker, this.view.approved)
  }

  /** Ticks or unticks a tracker by hand. */
  select(tracker: Judged, on: boolean): void {
    this.#ticks[tracker.name] = tick(tracker, on)
    saveTicks(this.profile, this.id, this.#ticks)
  }

  /** Once it is uploaded or deleted there is nothing left to tick. */
  forgetTicks(): void {
    forgetTicks(this.profile, this.id)
  }

  async loadOptions(): Promise<void> {
    try {
      ;[this.options, this.trackers] = await Promise.all([api.releaseOptions(this.profile), api.trackers(this.profile)])
    } catch (err) {
      this.error = words(err)
    }
  }

  #take(next: DraftView): void {
    if (next.seq < this.view.seq) return // an answer the stream has overtaken
    this.parts = { ...this.parts, ...next.parts }
    const seen = this.events.at(-1)?.seq ?? 0
    const fresh = next.events.filter((event) => event.seq > seen)
    if (fresh.length) this.events = [...this.events, ...fresh]
    this.view = next
    if (next.state !== 'closed') return
    this.forgetTicks()
    void this.#lookIfDeleted()
  }

  /** It closes once it is uploaded, and also when it is deleted in another window. */
  async #lookIfDeleted(): Promise<void> {
    try {
      await api.job(this.profile, this.id)
    } catch (err) {
      if (!this.#closed && err instanceof ApiError && err.status === 404) this.ongone()
    }
  }

  /** One request at a time, so a change is made on top of the one before it. Resolves to whether it was taken. */
  #send(call: () => Promise<DraftView>, rethrow = false): Promise<boolean> {
    this.saving++
    const done = this.#queue.then(async () => {
      try {
        this.#take(await call())
        this.error = ''
        return true
      } catch (err) {
        if (rethrow) throw err
        this.error = words(err)
        return false
      } finally {
        this.saving--
      }
    })
    this.#queue = done.catch(() => {})
    return done
  }

  change(changes: DraftChanges | ((request: DraftRequest) => DraftChanges)): Promise<boolean> {
    return this.#send(() =>
      api.changeDraft(this.profile, this.id, typeof changes === 'function' ? changes(this.request) : changes),
    )
  }

  /** Answers a part's question; throws what is wrong with an answer that does not fit. */
  answer(id: string, value: unknown): Promise<void> {
    return this.answers({ [id]: value })
  }

  /** The same for several at once: all are taken, or none. */
  async answers(answers: Record<string, unknown>): Promise<void> {
    const part = this.needsYou.find((name) => (this.parts[name].question?.id ?? '') in answers)
    this.answered = part ?? null
    await this.#send(() => api.changeDraft(this.profile, this.id, { answers }), true)
  }

  /** Says what a file is, or with null goes back to how it was matched. Throws why, when it does not fit. */
  setEpisode(file: string, edit: EpisodeEdit | null): Promise<void> {
    return this.setEpisodes({ [file]: edit })
  }

  /** The same for several files at once: all are taken, or none. */
  async setEpisodes(edits: Record<string, EpisodeEdit | null>): Promise<void> {
    await this.#send(() => {
      const episode_map = { ...this.request.episode_map }
      for (const [file, edit] of Object.entries(edits)) {
        if (edit) episode_map[file] = { ...episode_map[file], ...edit }
        else delete episode_map[file]
      }
      return api.changeDraft(this.profile, this.id, { episode_map })
    }, true)
  }

  /** Sets one claim ("" for none) of some episodes, or with null goes back to what their file names say. */
  claim(files: string[], claim: EpisodeClaim, value: string | null): void {
    void this.change((request) => {
      const episode_claims = { ...request.episode_claims }
      for (const file of files) {
        const { [claim]: _, ...rest } = episode_claims[file] ?? {}
        episode_claims[file] = value === null ? rest : { ...rest, [claim]: value }
      }
      return { episode_claims }
    })
  }

  redo(part: PartName): Promise<boolean> {
    return this.#send(() => api.redoDraft(this.profile, this.id, part))
  }

  undoRename(): Promise<boolean> {
    return this.#send(() => api.undoRename(this.profile, this.id))
  }

  async editNfo(tracker: string, nfo: string | null) {
    this.saving++
    try {
      const done = await api.editDraftNfo(this.profile, this.id, tracker, nfo)
      this.error = ''
      return done
    } catch (err) {
      this.error = words(err)
      return null
    } finally {
      this.saving--
    }
  }

  /** Says it may go out as it is, later, with the other approved ones. */
  approve(): Promise<boolean> {
    const trackers = this.going.map((tracker) => tracker.name)
    return this.#send(() => api.approveDraft(this.profile, this.id, trackers))
  }

  takeBack(): Promise<boolean> {
    return this.#send(() => api.takeBackDraft(this.profile, this.id))
  }

  /** Waits for what was just changed to be taken. Resolves to whether it can go out as it is now. */
  async settle(): Promise<boolean> {
    if (!this.saving) this.error = ''
    while (this.saving) await new Promise((done) => setTimeout(done, 50))
    return !this.error && this.ready
  }

  /** Resolves to whether it is on its way. */
  async upload(): Promise<boolean> {
    const trackers = this.going.map((tracker) => tracker.name)
    this.saving++
    try {
      await api.uploadDraft(this.profile, this.id, trackers)
      this.error = ''
      return true
    } catch (err) {
      this.error = words(err)
      return false
    } finally {
      this.saving--
    }
  }

  // -- the choices behind the new name --------------------------------------
  /** A choice as it stands: set here, or as it was found. */
  choice<K extends keyof RenameChoices>(key: K): RenameChoices[K] | undefined {
    const given = this.request.rename_choices[key]
    return given !== undefined ? (given as RenameChoices[K]) : this.parts.names.details.choices?.[key]
  }

  choose(changes: Partial<RenameChoices>): void {
    void this.change((request) => ({ rename_choices: { ...request.rename_choices, ...changes } }))
  }

  /** Back to what was found. */
  unchoose(key: keyof RenameChoices): void {
    void this.change((request) => {
      const { [key]: _, ...rest } = request.rename_choices
      return { rename_choices: Object.keys(rest).length ? rest : null }
    })
  }

  /** One tracker's own host, template or request; empty goes back to the profile's, or to none. */
  forTracker(field: 'tracker_hosts' | 'tracker_templates' | 'tracker_requests', tracker: string, value: string): void {
    void this.change((request) => {
      const { [tracker]: _, ...rest } = request[field]
      return { [field]: value ? { ...rest, [tracker]: value } : rest }
    })
  }

  /** Whether it is uploaded to a tracker, or only its torrent and NFO are made. */
  uploads(name: string): boolean {
    return (
      this.request.tracker_uploads[name] ??
      this.reviewed.find((tracker) => tracker.name === name)?.uploads ??
      this.trackers.find((tracker) => tracker.key === name)?.uploads ??
      true
    )
  }

  /** Uploads to a tracker or only makes its files, for this release. */
  setUploads(name: string, on: boolean): void {
    void this.change((request) => ({ tracker_uploads: { ...request.tracker_uploads, [name]: on } }))
  }

  /** What an upload to a tracker can say of itself, each as it stands for this release and as the profile has it. */
  uploadOptions(name: string): (UploadOption & { own: UploadOptionValue })[] {
    const given = this.request.tracker_options[name] ?? {}
    return (this.trackers.find((tracker) => tracker.key === name)?.options ?? []).map((option) => ({
      ...option,
      own: option.value,
      value: given[option.key] ?? option.value,
    }))
  }

  /** Sets one for this release; the profile's own value takes it back. */
  setUploadOption(name: string, key: string, value: UploadOptionValue): void {
    const own = this.trackers.find((tracker) => tracker.key === name)?.options.find((option) => option.key === key)
    void this.change((request) => {
      const { [name]: before, ...others } = request.tracker_options
      const { [key]: _, ...rest } = before ?? {}
      const now = value === own?.value ? rest : { ...rest, [key]: value }
      return { tracker_options: Object.keys(now).length ? { ...others, [name]: now } : others }
    })
  }

  /** What an upload to a tracker says of itself, in words: what is picked from a list, and then what is on. */
  said(name: string): { picked: string[]; on: string[] } {
    const options = this.uploadOptions(name)
    return {
      picked: options
        .filter((option) => option.kind === 'choice')
        .map(
          (option) => option.choices?.find((choice) => choice.value === option.value)?.label ?? String(option.value),
        ),
      on: options
        .filter((option) => option.kind !== 'choice' && option.value)
        .map((option) => (option.kind === 'integer' ? `${option.label} ${option.value}` : option.label)),
    }
  }

  /** The parts that need the person, in the page's order. */
  needsYou = $derived(
    PARTS.filter((part) => {
      if (!this.parts || !['needs_input', 'error'].includes(this.parts[part].state)) return false
      // one that is out already starts with no tracker: that is picked under Trackers, and nothing is wrong
      return !(this.view.archive && part === 'trackers' && !this.asked.length)
    }),
  )
  /** The review was made: from here on the page shows what goes out, also while some of it is made again. */
  made = $derived(Boolean(this.parts?.review.details.trackers?.length))
  /** The part being worked on, or the next one. */
  current = $derived(
    this.view?.state === 'working'
      ? (PARTS.find((part) => this.parts[part].state === 'working') ??
          PARTS.find((part) => this.parts[part].state === 'stale') ??
          null)
      : null,
  )
}
