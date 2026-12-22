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

export const api = {
  health: () => request<Health>('GET', '/api/health'),
  authStatus: () => request<AuthStatus>('GET', '/api/auth/status'),
  login: (username: string, password: string) =>
    request<{ ok: true }>('POST', '/api/auth/login', { username, password }),
  logout: () => request<{ ok: true }>('POST', '/api/auth/logout'),
  saveLogin: (settings: LoginSettings) => request<AuthStatus>('PUT', '/api/auth/settings', settings),
}
