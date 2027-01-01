// Thin typed client for /api. Errors carry the server's `detail` message.
import type { Look } from './appearance.svelte'

export type Health = {
  status: string
  name: string
  version: string
  /** Another one after each start. */
  started: string
}

export type AuthStatus = {
  enabled: boolean
  required: boolean
  logged_in: boolean
  local: boolean
  mode: 'enabled' | 'local' | null
  username: string | null
  trust_cgnat: boolean
  listening_locally: boolean
}

export type LoginSettings =
  | { enabled: false }
  | { enabled: true; username: string; password?: string; required: 'enabled' | 'local'; trust_cgnat: boolean }

export type Profiles = {
  profiles: string[]
  default: string | null
  problems: string[]
  /** Whether NfoForge has to be set up before anything else: nothing here yet, or left by an older one. */
  setup: '' | 'new' | 'upgrade'
  paths: { data_folder: string; profiles: string; templates: string; plugins: string; logs: string }
}

export type Finding = { severity: 'problem' | 'warning'; subject: string; message: string }

export type ProfileCheck = {
  profile: string
  path: string
  trackers_checked: string[]
  unknown_trackers: string[]
  findings: Finding[]
  problems: number
  warnings: number
}

export type Tracker = {
  /** Its name in a saved release. */
  key: string
  code: string
  name: string
  uploads: boolean
  credentials: string
  nfo_template: string
  /** An upload to it can say which request on the site it fills. */
  fills_requests: boolean
  /** Picked for a new release. */
  ticked: boolean
  /** What an upload can say of itself (promo, live or draft, anonymous), as the profile has it. */
  options: UploadOption[]
}

export type UploadOption = {
  key: string
  label: string
  kind: 'choice' | 'bool' | 'integer'
  value: UploadOptionValue
  choices?: { value: string; label: string }[]
  help?: string
}
export type UploadOptionValue = string | boolean | number

/** What a preset gives; anything left out is up to the profile. */
export type PresetValues = {
  trackers?: string[]
  image_host?: string
  screenshot_count?: number
  no_screenshots?: boolean
  review_screenshots?: boolean
  rename?: boolean
  filename_token?: string
  mode?: string
  skip_dupe_check?: boolean
  review?: boolean
  no_inject?: boolean
  token_overrides?: Record<string, string>
  prompt_tokens?: Record<string, string>
  plugin_options?: Record<string, string>
}

export type Preset = { name: string; settings: Record<string, string>; values: PresetValues }

export type PluginInfo = {
  id: string | null
  name: string
  version: string
  description: string
  source: string
  status: 'loaded' | 'failed' | 'missing'
  provides: string[]
  picked_for: string[]
  problem: string | null
  /** Its own buttons (PluginAction in nfoforge/plugins/api.py); `confirm` is asked first when there is any. */
  actions: PluginAction[]
}
export type PluginAction = { name: string; label: string; confirm: string }

// One of an input plugin's options (PluginOption in nfoforge/plugins/api.py), given to a run as text.
export type PluginOption = { name: string; label: string; kind: 'text' | 'file' | 'folder' | 'flag'; help: string }

export type Plugins = {
  enabled: boolean
  folders: string[]
  plugins: PluginInfo[]
  /** The plugin that reads the release; null for the built-in input. */
  input: { name: string | null; problem: string | null; options: PluginOption[] } | null
}

/** An NFO template a plugin repository has. */
export type OfferedTemplate = {
  name: string
  summary: string
  author: string
  repository: string
  repository_name: string
}

/** A newer NfoForge, and how far installing it is. */
export type Update = {
  current: string
  /** Null when there is none, or nobody wants to know. */
  latest: string | null
  url: string
  notes: string
  /** Only the Windows release with the tray icon replaces itself. */
  can_install: boolean
  step: '' | 'downloading' | 'checking' | 'waiting' | 'restarting'
  percent: number | null
  /** Why the last one was not installed. */
  error: string
}

/** One in the plugins folder, or on its way there. */
export type InstalledPlugin = {
  plugin_id: string
  name: string
  version: string
  /** Blank for one that is only going to be installed. */
  folder: string
  enabled: boolean
  shipped: boolean
  /** The repository it came from, or blank. */
  source: string
  change: { kind: 'install' | 'remove'; version: string } | null
  problem: string
}

export type InstalledPlugins = {
  plugins: InstalledPlugin[]
  /** Changes that failed as the server started. */
  problems: string[]
  /** Not from another device while no login is set. */
  may_change: boolean
  dev_folders: string[]
  can_restart: boolean
  restart_needed: boolean
}

export type CatalogPlugin = {
  id: string
  name: string
  summary: string
  author: string
  homepage: string
  repository: string
  repository_name: string
  /** The newest that fits here, or null. */
  version: string | null
  date: string
  changes: string
  /** A newer one that does not fit, and why. */
  newer: string
  installed: string | null
  state: 'new' | 'current' | 'update' | 'replace' | 'elsewhere' | 'unfit'
}

export type Catalog = {
  repositories: {
    url: string
    name: string
    token_set: boolean
    problem: string
    left_out: string[]
    plugins: number
    templates: number
  }[]
  plugins: CatalogPlugin[]
}

export type ZipDetails = {
  plugin_id: string
  name: string
  version: string
  sha256: string
  /** The version it replaces, "" when that does not say. */
  replaces: string | null
}

export type JobSummary = {
  title: string | null
  year: number | null
  media_type: string | null
  input_name: string | null
  file_count: number
  trackers: string[]
  uploaded_trackers: string[]
  uncertain_trackers: string[]
  input_path: string
}

export type JobListing = {
  id: string
  job_id: string
  name: string
  state: string
  created_at: string
  profile: string
  summary: JobSummary
  prepared: boolean
  media_available: boolean
  /** It went to a tracker, or may have. */
  archived: boolean
}

export type Choice = {
  value: string
  label: string
  /** Shown over it, such as the full path of the file it names. */
  title?: string
  /** What tells a title from others called the same; each is "" when it is not known. */
  about?: {
    title: string
    year: string
    kind: string
    original: string
    plot: string
    poster: string
    /** Who lists it and its number there, such as "TMDB 603", and its page. */
    source: string
    link: string
  }
}

export type QuestionField = {
  name: string
  title: string
  kind: 'text' | 'secret' | 'path'
  required: boolean
  default: string | null
}

/** What one tracker is about to be sent (nfoforge/core/workflow/review.py). */
export type ReviewedTracker = {
  name: string
  code: string
  label: string
  title: string
  nfo: string
  problem: string
  dupes: { name: string; url: string }[]
  selected: boolean
  screenshots: number
  image_host: string
}

export type ReviewAnswer = { trackers: string[]; nfos: Record<string, string> }

export type PairCheck = { group: string; name: string; state: 'pass' | 'warn' | 'fail'; message: string }

/** An encode and the source it was made from, as an input plugin matched them. */
export type Pair = {
  title: string
  source: string
  encode: string
  /** Both in seconds, source first; empty when either is unknown. */
  lengths: number[]
  /** `match`: whether both sides agree; null when they need not. */
  facts: { label: string; source: string; encode: string; match: boolean | null }[]
  /** Why the two may not belong together. */
  problems: string[]
  notes: string[]
  checks: PairCheck[]
  /** A frame of each can be shown. */
  frames?: boolean
  /** The question that changes its source, and the one it has now; `given` when a person picked it. */
  fix?: { id: string; path: string; given: boolean } | null
}

/** Where a plugin's files go once its question is answered with yes; no `files` when they are there already. */
export type FileMove = { folder: string; files: number; bytes: number; free: number | null; copies: boolean }

// A run's question, with what its shape's form needs (nfoforge/server/questions.py).
export type Question = {
  id: string
  kind: string
  prompt: string
  shape: 'confirm' | 'choice' | 'multi' | 'text' | 'fields' | 'mapping' | 'images' | 'review'
  hint: string
  options: Choice[]
  default: unknown
  listing?: string[]
  pairs?: Pair[]
  move?: FileMove | null
  minimum?: number
  maximum?: number
  numeric?: boolean
  optional?: boolean
  /** The answer is a path on the server, to browse for from `start`. */
  path?: '' | 'any' | 'file' | 'folder'
  start?: string
  fields?: QuestionField[]
  rows?: Choice[]
  episodes?: boolean
  candidates?: number
  automatic?: number[]
  comparison?: boolean
  images?: { url: string; name: string }[][]
  review_page?: string
  trackers?: ReviewedTracker[]
  screenshots?: { url: string; name: string }[]
  renames?: { from: string; to: string }[]
}

export type PendingQuestion = Question & { waiting: boolean }

export type RunEvent = { seq: number; kind: string; /** When, for a run's. */ at?: string; [key: string]: unknown }

export type RunOutcome = {
  state: string
  stage?: string
  job?: string | null
  error: string | null
  decision?: string | null
  trackers: Record<string, string>
}

export type Progress = {
  stage: string
  message: string
  current: number | null
  total: number | null
  percent: number | null
}

export type RunView = {
  id: string
  profile: string
  title: string
  started_at: string
  ended_at: string | null
  state: 'running' | 'waiting' | 'stopping' | 'ended'
  /** It was told to end at once. */
  cancelled: boolean
  seq: number
  events: RunEvent[]
  /** The draft it uploads, whose page shows it. */
  draft: string | null
  progress: Progress | null
  question: Question | null
  outcome: RunOutcome | null
}

export type RunList = { current: string | null; runs: Omit<RunView, 'events' | 'question'>[] }

/** What a release starts with; the rest is chosen on its page. */
export type StartOptions = {
  path: string
  preset?: string | null
  /** None: the preset's. */
  trackers?: string[] | null
  plugin_options?: Record<string, string>
}

export type PartName = 'input' | 'match' | 'episodes' | 'names' | 'trackers' | 'notes' | 'screenshots' | 'review'
export type PartState = 'stale' | 'working' | 'needs_input' | 'ready' | 'error'

export type Dupe = { name: string; url: string }
export type Rename = { from: string; to: string }

/** What a new name is built from (nfoforge/core/rename/choices.py). */
export type RenameChoices = {
  edition: string
  frame_size: string
  localization: string
  re_release: string
  streaming_service: string
  remux: boolean
  hybrid: boolean
  /** By name ("BLURAY"), "" for none. */
  quality: string
  release_group: string
  repack_reason: string
  proper_reason: string
  region: string
  distributor: string
}

export type DraftTracker = { name: string; code: string; label: string; problem: string; dupes: Dupe[] }

export type DraftReviewed = DraftTracker & {
  title: string
  selected: boolean
  screenshots: number
  image_host: string
  edited: boolean
  outdated: boolean
  /** Off in Settings: only its torrent and NFO are made, unless the request says otherwise. */
  uploads?: boolean
}

/** One file of a series, as it was matched. */
export type DraftEpisode = {
  /** Its name, with its folder when two share one. */
  file: string
  season: number | null
  episodes: number[]
  name: string | null
  /** unmatched: no episode; shared: another file has it too; unlisted: TVDB does not list it; title: the file name has
   * another episode's title; guessed: matched by its title alone. */
  problem: '' | 'unmatched' | 'shared' | 'unlisted' | 'title' | 'guessed'
  /** The episode whose title the file name has. */
  suggested: number | null
}

/** What a person said a file is. `episodes` can be text as it is typed ("1-2,5"). */
export type EpisodeEdit = { season?: number; episodes?: number[] | string; title?: string }

/** What one episode can have of its own, "" for none. */
export type EpisodeClaim =
  'edition' | 'frame_size' | 'localization' | 're_release' | 'streaming_service' | 'remux' | 'hybrid'
export type EpisodeClaims = Partial<Record<EpisodeClaim, string>>

/** An episode TVDB lists. */
export type TvdbEpisode = { season: number; episode: number; name: string | null; aired: string | null }

// What each part of a draft shows. Empty until it is first worked out, and kept while it is worked out again.
export type PartDetails = {
  input: {
    path: string
    files: string[]
    /** Minutes the file runs, and the film in it, which differ when it is sped up for PAL. Null for several files. */
    length: { file: number; film: number } | null
    disc: string | null
    comparison: string | null
    /** The disc's playlist that is used, and those it has. */
    playlist: string | null
    playlists: Choice[]
    /** Each encode with its source, when an input plugin says. */
    pairs: Pair[]
  }
  match: {
    title: string | null
    /** TMDB's own title, whichever is used. */
    tmdb_title: string
    /** The Radarr, Sonarr or Scryer it was known by. */
    known_by: string | null
    alt_titles: { title: string; countries: string[]; type: string }[]
    original_title: string | null
    year: number | null
    /** TMDB's own year, whichever is used, and the one in the file's name. */
    tmdb_year: number | null
    file_year: number | null
    media_type: string | null
    tmdb_id: string | null
    imdb_id: string | null
    tvdb_id: string | null
    mal_id: string | null
    genres: string[]
    plot: string | null
    poster_url: string | null
  }
  episodes: {
    series: boolean
    /** How the episodes are named, an `episode_formats` value. */
    format: string
    /** The TVDB ordering the files are matched to; null when TVDB lists no episodes. */
    order: string | null
    /** How alike titles have to be to match a file by its title, in percent; 0 for not at all. */
    title_match: number
    orders: { value: string; label: string; fit: string }[]
    files: DraftEpisode[]
    /** What is worth a second look: a stray file, an episode that is not there. */
    notes?: string[]
  }
  names: {
    enabled: boolean
    /** What is worth a second look: its length, or that the scene made it. */
    notes?: string[]
    names: string[]
    renames: Rename[]
    /** The new names go to hard links in this folder, and the files keep theirs; empty when not. */
    /** Where the files are once they have their names. */
    folder: string
    link_folder?: string
    choices: RenameChoices
    detected: RenameChoices
    given: (keyof RenameChoices)[]
    from_profile: (keyof RenameChoices)[]
    /** A series' files with what each one's own name claims, and what it is renamed with. */
    episodes: { file: string; detected: EpisodeClaims; claims: EpisodeClaims }[]
  }
  trackers: {
    checked: boolean
    trackers: DraftTracker[]
    /** The ones left out of this release, as they do not take its kind, by their code. */
    unsuited?: { code: string; reason: string }[]
  }
  notes: {
    release_notes: string
    encode_logs: string
    /** The VideoForge record they were found in. */
    encode_log_from?: string | null
    prompt_tokens: Record<string, string>
  }
  screenshots: {
    enabled: boolean
    generated: boolean
    comparison: boolean
    candidates: string[][]
    automatic: number[]
    picks: number[]
    minimum: number
    maximum: number
    images: string[]
    /** Screenshots that are online already; `shown` is the smaller one. */
    links: { url: string; shown: string }[]
    /** How a comparison's source is cropped (top, bottom, left, right); null when nothing is. */
    crop: Crop | null
    made: number
  }
  review: {
    trackers: DraftReviewed[]
    /** Each tracker's image host, by name ("Disabled" for none); known also when no NFO could be made. */
    hosts: Record<string, string>
    screenshots: string[]
    /** The audio and HDR pictures some tracker's template asks for, and why any was left out. */
    graphs: { file: string; label: string }[]
    graph_problems: string[]
    comparison: boolean
    renames: Rename[]
    /** Where qBittorrent finds the release; null when it is not used. */
    save_path: SaveLocation | null
    /** Where the upload sends the release first; null when it sends none. */
    send: { folder: string; problem: string } | null
  }
}

export type Crop = {
  /** given: here; manual: to be given here. */
  by: 'given' | 'script' | 'auto' | 'manual' | 'none'
  values: number[]
  source: [number, number]
  encode: [number, number]
}

/** `configured` is the profile's, null when that is left to qBittorrent. */
export type SaveLocation = { configured: string | null; path: string | null; problem: string; warning: string }

export type DraftPart<P extends PartName = PartName> = {
  state: PartState
  problem: string
  question: Question | null
  details: Partial<PartDetails[P]>
}

export type DraftParts = { [P in PartName]: DraftPart<P> }

/** What a draft was asked to be. A change to it is a PATCH of these; null puts one back. */
export type DraftRequest = {
  path: string
  trackers: string[]
  tmdb_id: string | null
  imdb_id: string | null
  tvdb_id: string | null
  mal_id: string | null
  alt_title: string | null
  year: number | null
  playlist: string | null
  episode_order: string | null
  episode_format: string | null
  /** How alike titles have to be, in percent; 0 matches none by title. */
  title_match: number | null
  /** By file, as the episodes part lists it. */
  episode_map: Record<string, EpisodeEdit>
  episode_claims: Record<string, EpisodeClaims>
  rename: boolean | null
  rename_choices: Partial<RenameChoices>
  /** Values that tokens have whatever the files say. */
  token_overrides: Record<string, string>
  /** The file name's template, instead of the profile's. */
  filename_token: string | null
  skip_dupe_check: boolean
  release_notes: string | null
  encode_logs: string | null
  prompt_tokens: Record<string, string>
  screenshot_count: number | null
  screenshot_dir: string | null
  screenshot_urls: string | null
  own_comparison: boolean
  crop: number[]
  re_sync: number
  no_screenshots: boolean
  picks: number[]
  comparison_source: string | null
  comparison_script: string | null
  image_host: string | null
  tracker_hosts: Record<string, string>
  tracker_templates: Record<string, string>
  /** The request each upload fills: its number, or its page's address. */
  tracker_requests: Record<string, string>
  /** Whether it is uploaded to a tracker or only its files are made, by the tracker's name, over what Settings says. */
  tracker_uploads: Record<string, boolean>
  /** What an upload says of itself, by the tracker's name and the option, over what Settings says. */
  tracker_options: Record<string, Record<string, UploadOptionValue>>
  no_inject: boolean
  save_path: string | null
}

export type DraftChanges = { [K in keyof Omit<DraftRequest, 'path'>]?: DraftRequest[K] | null } & {
  answers?: Record<string, unknown>
}

export type DraftView = {
  id: string
  profile: string
  name: string
  state: 'working' | 'needs_input' | 'error' | 'ready' | 'uploading' | 'closed'
  ready: boolean
  seq: number
  request: DraftRequest
  answers: Record<string, unknown>
  /** Those changed since the last view. */
  parts: Partial<DraftParts>
  progress: Progress | null
  events: RunEvent[]
  error: string | null
  /** The run that uploads it, or did last. */
  run: string | null
  /** What an upload that failed renamed. */
  renamed: Rename[]
  /** The run it waits for. */
  blocked_by: string | null
  /** The trackers it was approved for, to go out with the other approved ones. */
  approved: string[] | null
  /** The review is turned off: it uploads once it is ready, unless something is changed first. */
  by_itself: boolean
  /** It is out already and being sent to more trackers: who has it, or may, by name. */
  archive: { uploaded: string[]; uncertain: string[] } | null
  /** On its way out, behind the ones before it. */
  queued: boolean
}

/** The folder new releases are taken from. */
export type Watching = {
  folder: string
  problem: string
  /** New there, and maybe still being copied. */
  waiting: string[]
}

/** A draft as the Releases page lists it. */
export type DraftRow = {
  id: string
  name: string
  summary: JobListing['summary']
  /** null when it was not opened since the server started. */
  state: DraftView['state'] | null
  approved_at: string | null
  queued: boolean
  error: string | null
}

export type DraftNfo = { nfo: string; made: string; edited: boolean; outdated: boolean }

export type ReleaseOptions = {
  choices: {
    edition: string[]
    frame_size: string[]
    localization: string[]
    re_release: string[]
    streaming_service: string[]
    quality: { value: string; label: string; disc: boolean; web: boolean }[]
    repack_reason: string[]
    proper_reason: string[]
  }
  episode_formats: { value: string; label: string }[]
  image_hosts: string[]
  templates: string[]
  /** The torrent clients an upload is added to. */
  clients: string[]
  /** The release notes kept for reuse, by name. */
  notes: Record<string, string>
}

/** `modified` is in seconds since 1970. */
export type BrowseEntry = { name: string; path: string; dir: boolean; size: number | null; modified: number | null }
export type Listing = { path: string; parent: string | null; entries: BrowseEntry[]; home: string }

/** Folders of the server to go back to: those last picked from, newest first, and those pinned. */
export type Folders = { recent: string[]; pinned: string[] }

export type JobDetail = JobListing & {
  stage: string | null
  error: string | null
  uploaded_trackers: string[]
  uncertain_trackers: string[]
  /** The trackers it was being sent to when NfoForge closed. */
  cut_off_trackers: { name: string; label: string }[]
  pending: PendingQuestion | null
}

/** What a finished release made, to upload it by hand. */
export type ReleaseFiles = {
  mediainfo: string
  trackers: {
    name: string
    label: string
    title: string
    /** Whether its torrent is still there. */
    torrent: boolean
    nfo: string
    uploaded: boolean
    /** A person said that it was uploaded, which can be taken back. */
    by_hand: boolean
  }[]
}

export type SearchResult = {
  query: string | null
  results: {
    key: string
    tmdb_id: string
    title: string
    year: string | number | null
    media_type: string
    preferred: boolean
    /** Its original title, when that is another one. */
    original?: string
    plot?: string
    poster?: string
  }[]
}

/** A title clean-up rule: a regular expression, and what replaces it. */
export type Rule = [pattern: string, replacement: string]

export type UserToken = { name: string; value: string; type: 'FileToken' | 'NfoToken'; description: string }

// A Chevereto site, or a Radarr, Sonarr or Scryer (`app` says which). Its password or API key is never sent: `set` names the ones filled in. Leaving one out of a save
// keeps it.
export type Site = {
  id?: string
  label: string
  enabled: boolean
  base_url: string
  set?: string[]
  user?: string
  password?: string
  api_key?: string
  app?: string
  /** For an Enc0re: claim what is uploaded. */
  claim?: boolean
}

/** What there is to do on one Enc0re site, or the `error` it gave. */
export type GroupWork = {
  site: string
  name: string
  url: string
  error: string
  claims: { id: number; title: string; season: number | null; variant: string; expires: string; url: string }[]
  requests: { title: string; season: number | null; variant: string; source: string; reward: string; url: string }[]
}

/** Who has claimed a release on one Enc0re site. With an `error` there is no more than that. */
export type ReleaseClaim = {
  site: string
  name: string
  error: string
  work?: string
  /** Why it is nothing the group claims. */
  problem?: string
  /** Why it can't be claimed now. */
  blocked?: string
  warnings: string[]
  free?: boolean
  automatic?: boolean
  claim?: { member: string; mine: boolean; expires: string } | null
}

// A profile's settings as a form (nfoforge/core/profile_settings.py). A secret's value is never sent: `set` says whether
// it is filled in.
export type SettingField = {
  path: string
  key: string
  label: string
  kind:
    | 'bool'
    | 'integer'
    | 'float'
    | 'text'
    | 'choice'
    | 'secret'
    | 'color'
    | 'order'
    | 'words'
    | 'rules'
    | 'tokens'
    | 'sites'
    | 'json'
  value: unknown
  choices?: Choice[]
  set?: boolean
  /** For a tool left empty: the one in use. */
  found?: string
  help?: string
  /** A path on the server, and what it is. */
  browse?: 'file' | 'folder'
  /** For the clean-up rules: the ones NfoForge comes with. */
  default?: unknown
}

export type SettingGroup = { path: string; title: string; fields: SettingField[]; groups: SettingGroup[] }

export type SettingsForm = {
  profile: string
  path: string
  version: string
  problem: string | null
  sections: SettingGroup[]
}

// What the name settings make of an example release (nfoforge/core/name_examples.py), by setting path.
export type Examples = {
  files: Record<string, string>
  names: Record<string, string>
  title: string
  clean_title: string
}

export type Token = { name: string; description: string; type: UserToken['type'] }

/** A Jinja function or filter one of the profile's plugins adds. */
export type TemplateHelper = { name: string; kind: 'function' | 'filter'; arguments: string; description: string }

export type TemplateList = {
  folder: string
  templates: { name: string; used_by: { profile: string; tracker: string }[] }[]
}

export type Template = { name: string; text: string; version: string }

export type TemplateKind = 'movie' | 'series'

export type TemplatePreview = {
  /** The tracker a draft's preview is made for. */
  tracker: string | null
  /** The draft is still being worked out: ask again. */
  waiting: boolean
  output: string
  error: string | null
  line: number | null
  /** Names no token has: they come out as nothing. */
  unknown: string[]
  /** The prompt_ tokens it asks for at upload. */
  prompts: string[]
}

export type SettingsSaved = SettingsForm & { changed: string[]; backup: string | null }

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

const request = <T>(method: string, path: string, body?: unknown): Promise<T> =>
  answer(method, path, body).then((response) => response.json())

async function answer(method: string, path: string, body?: unknown): Promise<Response> {
  const file = body instanceof Blob
  const text = body === undefined || file ? undefined : JSON.stringify(body)
  const response = await fetch(path, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': file ? 'application/zip' : 'application/json' },
    body: file ? body : text,
    // a small change gets there also when the page is closed right after (browsers take 64 KB of these)
    keepalive: method === 'PATCH' && Boolean(text && text.length < 30_000),
  })
  if (!response.ok) {
    let detail = response.statusText
    try {
      const data = await response.json()
      if (typeof data.detail === 'string') detail = data.detail
    } catch {
      // not JSON: keep the status text
    }
    throw new ApiError(response.status, detail)
  }
  return response
}

const base = (profile: string) => `/api/profiles/${encodeURIComponent(profile)}`
const draftBase = (profile: string, id: string) => `${base(profile)}/drafts/${encodeURIComponent(id)}`

function query(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) if (value) search.set(key, value)
  const text = search.toString()
  return text ? `?${text}` : ''
}

export type LogFile = { name: string; size: number; changed: number; current: boolean }
export type Pile = { count: number; size: number }
/** What the working folder takes up. */
export type Storage = {
  folder: string
  generated: Pile
  /** Those old enough to clear. */
  old_generated: Pile
  /** Old ones a release that is not finished still needs. */
  in_use: number
  finished: Pile
  old_finished: Pile
}
export type Cleared = { items: number; size: number; problems: string[] }

/** What to do with a name that is taken. */
export type NameConflict = 'keep_both' | 'skip' | 'replace'
export type BackupContents = {
  made_by: string
  created: string
  credentials: boolean
  entries: {
    kind: string
    name: string
    becomes: string
    what: 'new' | 'renamed' | 'skipped' | 'replaced' | 'unchanged'
  }[]
}

export const api = {
  logs: () => request<{ folder: string; files: LogFile[] }>('GET', '/api/logs'),
  log: async (name: string) => (await answer('GET', `/api/logs/${encodeURIComponent(name)}`)).text(),
  logFile: (name: string) => `/api/logs/${encodeURIComponent(name)}?whole=true`,
  report: (profile: string) => request<{ text: string }>('GET', `${base(profile)}/report`),
  storage: (profile: string, days: number) =>
    request<Storage>('GET', `${base(profile)}/storage${query({ days: String(days) })}`),
  clearStorage: (profile: string, days: number, finished: boolean) =>
    request<Cleared>('POST', `${base(profile)}/storage/clear`, { days, finished }),
  backup: async (credentials: boolean) => (await answer('POST', '/api/backup', { credentials })).blob(),
  readBackup: (zip: File, conflict: NameConflict) =>
    request<BackupContents>('POST', `/api/backup/restore${query({ conflict })}`, zip),
  restoreBackup: (zip: File, conflict: NameConflict) =>
    request<{ said: string }>('POST', `/api/backup/restore${query({ conflict, apply: 'true' })}`, zip),
  apiKey: () => request<{ set: boolean }>('GET', '/api/auth/key'),
  makeApiKey: () => request<{ key: string }>('POST', '/api/auth/key'),
  removeApiKey: () => request<{ set: boolean }>('DELETE', '/api/auth/key'),
  health: () => request<Health>('GET', '/api/health'),
  update: (profile: string) => request<Update>('GET', `/api/update${query({ profile })}`),
  installUpdate: (version: string) => request<Update>('POST', '/api/update/install', { version }),
  authStatus: () => request<AuthStatus>('GET', '/api/auth/status'),
  login: (username: string, password: string) =>
    request<{ ok: true }>('POST', '/api/auth/login', { username, password }),
  logout: () => request<{ ok: true }>('POST', '/api/auth/logout'),
  setup: (importFrom: string) =>
    request<{ said: string; needed: Profiles['setup'] }>('POST', '/api/setup', { import_from: importFrom }),
  profiles: () => request<Profiles>('GET', '/api/profiles'),
  createProfile: (name: string, copyOf: string | null) =>
    request<{ name: string }>('POST', '/api/profiles', { name, copy_of: copyOf }),
  /** Null when nothing was chosen in it. */
  appearance: (profile: string) => request<{ look: Partial<Look> | null }>('GET', `${base(profile)}/appearance`),
  saveAppearance: (profile: string, look: Look) => request<{ look: Look }>('PUT', `${base(profile)}/appearance`, look),
  deleteProfile: (profile: string) => request<{ kept: string }>('DELETE', base(profile)),
  check: (profile: string, trackers?: string) =>
    request<ProfileCheck>('GET', `${base(profile)}/check${query({ trackers })}`),
  trackers: (profile: string) => request<Tracker[]>('GET', `${base(profile)}/trackers`),
  presets: (profile: string) => request<Preset[]>('GET', `${base(profile)}/presets`),
  savePreset: (profile: string, name: string, values: PresetValues, was: string | null, replace = false) =>
    request<{ name: string }>('PUT', `${base(profile)}/presets/${encodeURIComponent(name)}`, { values, was, replace }),
  deletePreset: (profile: string, name: string) =>
    request<{ deleted: string }>('DELETE', `${base(profile)}/presets/${encodeURIComponent(name)}`),
  testLibrary: (profile: string, library: { app: string; url: string; api_key: string; id: string }) =>
    request<{ found: string }>('POST', `${base(profile)}/libraries/test`, library),
  testSendFolder: (profile: string, folder: string) =>
    request<{ found: string }>('POST', `${base(profile)}/send-folder/test`, { folder }),
  testClient: (profile: string, client: string, changes: Record<string, unknown>) =>
    request<{ found: string }>('POST', `${base(profile)}/clients/${client}/test`, { changes }),
  testEnc0re: (profile: string, site: { url: string; api_key: string; id: string }) =>
    request<{ found: string }>('POST', `${base(profile)}/enc0re/test`, site),
  hasClaims: (profile: string) => request<{ sites: number }>('GET', `${base(profile)}/enc0re`),
  claims: (profile: string) => request<GroupWork[]>('GET', `${base(profile)}/claims`),
  renewClaim: (profile: string, site: string, claim: number) =>
    request<{ renewed: true }>('POST', `${base(profile)}/claims/${encodeURIComponent(site)}/${claim}/renew`),
  draftClaims: (profile: string, id: string) => request<ReleaseClaim[]>('GET', `${draftBase(profile, id)}/claims`),
  claimDraft: (profile: string, id: string, site: string) =>
    request<ReleaseClaim>('POST', `${draftBase(profile, id)}/claims/${encodeURIComponent(site)}`),
  plugins: (profile: string) => request<Plugins>('GET', `${base(profile)}/plugins`),
  runPluginAction: (profile: string, id: string, action: string) =>
    request<{ message: string }>(
      'POST',
      `${base(profile)}/plugins/${encodeURIComponent(id)}/actions/${encodeURIComponent(action)}`,
    ),
  installedPlugins: () => request<InstalledPlugins>('GET', '/api/plugins'),
  pluginCatalog: (fresh = false) => request<Catalog>('GET', `/api/plugins/catalog${fresh ? '?fresh=true' : ''}`),
  pluginUpdates: (profile: string) => request<CatalogPlugin[]>('GET', `/api/plugins/updates${query({ profile })}`),
  installPlugin: (repository: string, id: string, version: string) =>
    request<InstalledPlugins>('POST', '/api/plugins/install', { repository, id, version }),
  inspectPlugin: (zip: File) => request<ZipDetails>('POST', '/api/plugins/zip', zip),
  installPluginZip: (zip: File, sha256: string) =>
    request<InstalledPlugins>('POST', `/api/plugins/zip${query({ sha256 })}`, zip),
  enablePlugin: (id: string, enabled: boolean) =>
    request<InstalledPlugins>('PUT', `/api/plugins/installed/${encodeURIComponent(id)}`, { enabled }),
  removePlugin: (id: string) => request<InstalledPlugins>('DELETE', `/api/plugins/installed/${encodeURIComponent(id)}`),
  takeBackPlugin: (id: string) => request<InstalledPlugins>('DELETE', `/api/plugins/changes/${encodeURIComponent(id)}`),
  addPluginRepository: (url: string, token: string) =>
    request<Catalog>('POST', '/api/plugins/repositories', { url, token }),
  removePluginRepository: (url: string) => request<Catalog>('DELETE', `/api/plugins/repositories${query({ url })}`),
  restart: () => request<{ restarting: true }>('POST', '/api/restart'),
  watching: (profile: string) => request<Watching | null>('GET', `${base(profile)}/watching`),
  jobs: (profile: string, waiting = false) =>
    request<JobListing[]>('GET', `${base(profile)}/jobs${waiting ? '?waiting=true' : ''}`),
  job: (profile: string, id: string) => request<JobDetail>('GET', `${base(profile)}/jobs/${encodeURIComponent(id)}`),
  /** By the movies' TMDB IDs, for the first twelve; one TMDB does not say is left out. */
  runtimes: (profile: string, movies: string[]) =>
    request<Record<string, number>>(
      'GET',
      `${base(profile)}/runtimes?${new URLSearchParams(movies.slice(0, 12).map((id) => ['movie', id]))}`,
    ),
  search: (profile: string, path: string, q?: string) =>
    request<SearchResult>('GET', `${base(profile)}/search${query({ path, query: q })}`),
  settings: (profile: string) => request<SettingsForm>('GET', `${base(profile)}/settings`),
  saveSettings: (profile: string, version: string, changes: Record<string, unknown>) =>
    request<SettingsSaved>('PUT', `${base(profile)}/settings`, { version, changes }),
  examples: (profile: string, changes: Record<string, unknown>, title?: string) =>
    request<Examples>('POST', `${base(profile)}/settings/examples`, { changes, title }),
  tokens: () => request<Token[]>('GET', '/api/tokens'),
  templateHelpers: (profile: string) => request<TemplateHelper[]>('GET', `${base(profile)}/template-helpers`),
  testWebhook: (profile: string) => request<{ sent: boolean }>('POST', `${base(profile)}/webhook/test`),
  templates: () => request<TemplateList>('GET', '/api/templates'),
  template: (template: string) => request<Template>('GET', `/api/templates/${encodeURIComponent(template)}`),
  offeredTemplates: () => request<OfferedTemplate[]>('GET', '/api/templates-offered'),
  offeredTemplate: (repository: string, name: string) =>
    request<{ text: string }>('GET', `/api/templates-offered/text${query({ repository, name })}`),
  createTemplate: (template: { name: string; kind?: TemplateKind; text?: string }) =>
    request<Template>('POST', '/api/templates', template),
  saveTemplate: (template: string, text: string, version: string) =>
    request<Template>('PUT', `/api/templates/${encodeURIComponent(template)}`, { text, version }),
  /** In every profile and draft that uses it. */
  renameTemplate: (template: string, name: string) =>
    request<{ name: string; profiles: string[] }>('POST', `/api/templates/${encodeURIComponent(template)}/rename`, {
      name,
    }),
  deleteTemplate: (profile: string, template: string) =>
    request<{ kept: string; cleared: number }>('DELETE', `${base(profile)}/templates/${encodeURIComponent(template)}`),
  previewTemplate: (
    profile: string,
    body: {
      text: string
      kind?: TemplateKind
      prompts?: Record<string, string>
      changes?: Record<string, unknown>
      /** Fill it in from this draft in place of an example. */
      draft?: string
      /** The template's name, to pick one of the draft's trackers that uses it. */
      template?: string
    },
  ) => request<TemplatePreview>('POST', `${base(profile)}/templates/preview`, body),
  saveLogin: (settings: LoginSettings) => request<AuthStatus>('PUT', '/api/auth/settings', settings),
  resume: (profile: string, job: string, answers: Record<string, unknown> = {}) =>
    request<RunView>('POST', `${base(profile)}/jobs/${encodeURIComponent(job)}/resume`, { answers }),
  releaseOptions: (profile: string) => request<ReleaseOptions>('GET', `${base(profile)}/release-options`),
  saveNote: (profile: string, note: string, text: string) =>
    request<{ notes: Record<string, string> }>('PUT', `${base(profile)}/release-notes/${encodeURIComponent(note)}`, {
      text,
    }),
  deleteNote: (profile: string, note: string) =>
    request<{ notes: Record<string, string> }>('DELETE', `${base(profile)}/release-notes/${encodeURIComponent(note)}`),
  createDraft: (profile: string, options: StartOptions) =>
    request<DraftView>('POST', `${base(profile)}/drafts`, options),
  extendJob: (profile: string, id: string) =>
    request<DraftView>('POST', `${base(profile)}/jobs/${encodeURIComponent(id)}/extend`),
  reopenJob: (profile: string, id: string, there: string[]) =>
    request<DraftView>('POST', `${base(profile)}/jobs/${encodeURIComponent(id)}/reopen`, { there }),
  renameJob: (profile: string, id: string, name: string) =>
    request<{ name: string }>('PUT', `${base(profile)}/jobs/${encodeURIComponent(id)}/name`, { name }),
  releaseFiles: (profile: string, id: string) =>
    request<ReleaseFiles>('GET', `${base(profile)}/jobs/${encodeURIComponent(id)}/files`),
  /** Says that a person uploaded it to a tracker, by its name, or takes that back. */
  uploadedByHand: (profile: string, id: string, tracker: string, uploaded: boolean) =>
    request<ReleaseFiles>(
      'PUT',
      `${base(profile)}/jobs/${encodeURIComponent(id)}/uploaded/${encodeURIComponent(tracker)}`,
      { uploaded },
    ),
  /** Where one is downloaded: "all.zip", or a tracker's name with "torrent" or "nfo". */
  releaseFile: (profile: string, id: string, file: string) =>
    `${base(profile)}/jobs/${encodeURIComponent(id)}/files/${file}`,
  settleJob: (profile: string, id: string, trackers: Record<string, boolean>) =>
    request<{ uncertain_trackers: string[] }>('POST', `${base(profile)}/jobs/${encodeURIComponent(id)}/settle`, {
      trackers,
    }),
  deleteJob: (profile: string, id: string) =>
    request<{ deleted: string }>('DELETE', `${base(profile)}/jobs/${encodeURIComponent(id)}`),
  drafts: (profile: string) => request<DraftRow[]>('GET', `${base(profile)}/drafts`),
  uploadApproved: (profile: string) => request<{ added: number }>('POST', `${base(profile)}/drafts/approved/upload`),
  stopApproved: (profile: string) => request<{ stopped: true }>('POST', `${base(profile)}/drafts/approved/stop`),
  approveDraft: (profile: string, id: string, trackers: string[]) =>
    request<DraftView>('POST', `${draftBase(profile, id)}/approve`, { trackers }),
  takeBackDraft: (profile: string, id: string) => request<DraftView>('DELETE', `${draftBase(profile, id)}/approve`),
  draft: (profile: string, id: string) => request<DraftView>('GET', draftBase(profile, id)),
  changeDraft: (profile: string, id: string, changes: DraftChanges) =>
    request<DraftView>('PATCH', draftBase(profile, id), changes),
  deleteDraft: (profile: string, id: string) => request<{ deleted: string }>('DELETE', draftBase(profile, id)),
  redoDraft: (profile: string, id: string, part: PartName) =>
    request<DraftView>('POST', `${draftBase(profile, id)}/parts/${part}/redo`),
  undoRename: (profile: string, id: string) => request<DraftView>('POST', `${draftBase(profile, id)}/undo-rename`),
  draftEpisodes: (profile: string, id: string) => request<TvdbEpisode[]>('GET', `${draftBase(profile, id)}/episodes`),
  draftAudio: (profile: string, id: string) =>
    request<{ file: string; tracks: string[] }>('GET', `${draftBase(profile, id)}/audio`),
  draftSpectrum: (profile: string, id: string, track: number) =>
    answer('GET', `${draftBase(profile, id)}/audio/${track}`).then((response) => response.blob()),
  pairFrame: (profile: string, id: string, pair: number, side: 'source' | 'encode', at: number) =>
    answer('GET', `${draftBase(profile, id)}/pairs/${pair}/${side}?at=${at}`).then((response) => response.blob()),
  draftNfo: (profile: string, id: string, tracker: string) =>
    request<DraftNfo>('GET', `${draftBase(profile, id)}/nfo/${tracker}`),
  editDraftNfo: (profile: string, id: string, tracker: string, nfo: string | null) =>
    request<DraftNfo>('PUT', `${draftBase(profile, id)}/nfo/${tracker}`, { nfo }),
  /** Sends it, or has it wait for the one that goes on. */
  uploadDraft: (profile: string, id: string, trackers: string[]) =>
    request<RunView | { queued: true }>('POST', `${draftBase(profile, id)}/upload`, { trackers }),
  draftFile: (profile: string, id: string, kind: 'candidates' | 'picked' | 'graphs', name: string, made: number) =>
    `${draftBase(profile, id)}/files/${kind}/${encodeURIComponent(name)}?made=${made}`,
  runs: () => request<RunList>('GET', '/api/runs'),
  run: (id: string) => request<RunView>('GET', `/api/runs/${id}`),
  answer: (run: string, id: string, value: unknown) =>
    request<RunView>('POST', `/api/runs/${run}/answer`, { id, value }),
  stop: (run: string) => request<RunView>('POST', `/api/runs/${run}/stop`),
  cancel: (run: string) => request<RunView>('POST', `/api/runs/${run}/cancel`),
  folders: () => request<Folders>('GET', '/api/folders'),
  usedFolder: (path: string) => request<Folders>('POST', '/api/folders/recent', { path }),
  pinFolder: (path: string, pinned: boolean) => request<Folders>('PUT', '/api/folders/pinned', { path, pinned }),
  /** The state of what is in a folder and was worked on already, by its path. */
  knownReleases: (profile: string, path: string) =>
    request<Record<string, string>>('GET', `${base(profile)}/known-releases${query({ path })}`),
  browse: (path = '') => request<Listing>('GET', `/api/browse${query({ path })}`),
  encodeLog: (path: string) => request<{ log: string }>('GET', `/api/encode-log${query({ path })}`),
}

/** Whether the server says that what `look` asks for is not there (404), or is not what it was (409). A server that
 * cannot be reached says neither. */
const isGone = (look: () => Promise<unknown>): Promise<boolean> =>
  look().then(
    () => false,
    (err) => err instanceof ApiError && [404, 409].includes(err.status),
  )

/** Follow a stream of views: `onview` gets one each time something changes, with only what is new since the last. Ends
 * with the view that is `last`, or with `ongone` once `look` finds that there is nothing to follow any more. Returns a
 * function that stops following. */
function follow<V extends { seq: number }>(
  url: string,
  after: number,
  last: (view: V) => boolean,
  onview: (view: V) => void,
  look: () => Promise<unknown>,
  onerror?: () => void,
  ongone?: () => void,
): () => void {
  let source: EventSource | null = null
  let closed = false
  const open = () => {
    source = new EventSource(`${url}?after=${after}`)
    source.onmessage = (message) => {
      const view = JSON.parse(message.data) as V
      after = view.seq
      onview(view)
      if (last(view)) source?.close()
    }
    source.onerror = async () => {
      // closed by itself, it was refused; the browser does not say with what status
      const refused = source?.readyState === EventSource.CLOSED
      // the server closes the stream at its end; anything else, reopen from where it got to
      source?.close()
      if (closed) return
      onerror?.()
      if (refused && ongone && (await isGone(look))) {
        if (!closed) ongone()
        return
      }
      setTimeout(() => !closed && open(), 2000)
    }
  }
  open()
  return () => {
    closed = true
    source?.close()
  }
}

export const followRun = (id: string, onview: (view: RunView) => void, onerror?: () => void, ongone?: () => void) =>
  follow<RunView>(
    `/api/runs/${id}/stream`,
    0,
    (view) => view.state === 'ended',
    onview,
    () => api.run(id),
    onerror,
    ongone,
  )

export const followDraft = (
  profile: string,
  id: string,
  after: number,
  onview: (view: DraftView) => void,
  onerror?: () => void,
  ongone?: () => void,
) =>
  follow<DraftView>(
    `${draftBase(profile, id)}/stream`,
    after,
    (view) => view.state === 'closed',
    onview,
    () => api.draft(profile, id),
    onerror,
    ongone,
  )
