// Thin typed client for /api. Errors carry the server's `detail` message.

export type Health = { status: string; name: string; version: string }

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

export type Tracker = { code: string; name: string; uploads: boolean; credentials: string; nfo_template: string }

export type Preset = { name: string; settings: Record<string, string> }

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
}

export type PendingQuestion = {
  id: string
  prompt: string
  shape: string
  options: { value: string; label: string }[]
  hint: string
  waiting: boolean
}

export type JobDetail = JobListing & {
  stage: string | null
  error: string | null
  uploaded_trackers: string[]
  uncertain_trackers: string[]
  pending: PendingQuestion | null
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
  }[]
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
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
  return response.json() as Promise<T>
}

const base = (profile: string) => `/api/profiles/${encodeURIComponent(profile)}`

function query(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) if (value) search.set(key, value)
  const text = search.toString()
  return text ? `?${text}` : ''
}

export const api = {
  health: () => request<Health>('GET', '/api/health'),
  authStatus: () => request<AuthStatus>('GET', '/api/auth/status'),
  login: (username: string, password: string) =>
    request<{ ok: true }>('POST', '/api/auth/login', { username, password }),
  logout: () => request<{ ok: true }>('POST', '/api/auth/logout'),
  profiles: () => request<Profiles>('GET', '/api/profiles'),
  check: (profile: string, trackers?: string) =>
    request<ProfileCheck>('GET', `${base(profile)}/check${query({ trackers })}`),
  trackers: (profile: string) => request<Tracker[]>('GET', `${base(profile)}/trackers`),
  presets: (profile: string) => request<Preset[]>('GET', `${base(profile)}/presets`),
  jobs: (profile: string, waiting = false) =>
    request<JobListing[]>('GET', `${base(profile)}/jobs${waiting ? '?waiting=true' : ''}`),
  job: (profile: string, id: string) => request<JobDetail>('GET', `${base(profile)}/jobs/${encodeURIComponent(id)}`),
  search: (profile: string, path: string, q?: string) =>
    request<SearchResult>('GET', `${base(profile)}/search${query({ path, query: q })}`),
  saveLogin: (settings: LoginSettings) => request<AuthStatus>('PUT', '/api/auth/settings', settings),
}
