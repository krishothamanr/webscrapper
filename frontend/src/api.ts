import type { Candidate, Job, LookupRequest, Pin, PinDetail, Profile, SavedProfile, SearchDetail, SearchEntry } from './types'

export class AuthError extends Error {}
export class ApiError extends Error {}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('x-requested-with', 'profile-scout')
  let res: Response
  try {
    res = await fetch(path, { ...init, headers })
  } catch {
    throw new ApiError("Can't reach the server. Check your connection and try again.")
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null)
    if (res.status === 401) throw new AuthError(typeof body?.detail === 'string' ? body.detail : 'Log in first')
    throw new ApiError(typeof body?.detail === 'string' ? body.detail : `Request failed (${res.status})`)
  }
  return res.status === 204 ? (undefined as T) : res.json()
}

const healthy = () =>
  fetch('/api/health', { signal: AbortSignal.timeout(20_000) }).then(
    (r) => r.ok,
    () => false,
  )

export async function wake(onWaiting: () => void) {
  const slow = setTimeout(onWaiting, 1500)
  try {
    const deadline = Date.now() + 90_000
    while (!(await healthy())) {
      if (Date.now() >= deadline) throw new ApiError("The server didn't start. Try again in a minute.")
      await sleep(3000)
    }
  } finally {
    clearTimeout(slow)
  }
}

const send = <T>(path: string, body: unknown, method = 'POST') =>
  call<T>(path, { method, headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })

type Detail = { detail: string }
export type Started = { job_id: string; search_id: string; key: string }

export const me = () => call<{ email: string }>('/api/auth/me')
export const login = (email: string, password: string) => send<{ email: string }>('/api/auth/login', { email, password })
export const register = (email: string, password: string) => send<{ email: string }>('/api/auth/register', { email, password })
export const forgot = (email: string) => send<Detail>('/api/auth/forgot', { email })
export const reset = (token: string, password: string) => send<{ email: string }>('/api/auth/reset', { token, password })
export const logout = () => call<void>('/api/auth/logout', { method: 'POST' })

export const parseQuery = (text: string) => send<LookupRequest>('/api/parse', { text })

export const findCandidates = (req: LookupRequest) =>
  send<{ candidates: Candidate[]; search_id: string }>('/api/candidates', req)

export function startProfile(req: LookupRequest, c: Candidate, searchId: string, pdf: File | null = null) {
  const form = new FormData()
  form.set('request', JSON.stringify(req))
  form.set('candidate', JSON.stringify(c))
  form.set('search_id', searchId)
  if (pdf) form.set('linkedin_pdf', pdf)
  return call<Started>('/api/profiles', { method: 'POST', body: form })
}

export function startDocument(pdf: File) {
  const form = new FormData()
  form.set('document', pdf)
  return call<Started>('/api/documents', { method: 'POST', body: form })
}

const id = encodeURIComponent
export const listHistory = () => call<SearchEntry[]>('/api/history')
export const getSearch = (searchId: string) => call<SearchDetail>(`/api/history/${id(searchId)}`)
export const deleteSearch = (searchId: string) => call<void>(`/api/history/${id(searchId)}`, { method: 'DELETE' })
export const pinProfile = (saved: SavedProfile) => send<Pin>('/api/pins', { search_id: saved.searchId, key: saved.key })
export const listPins = () => call<Pin[]>('/api/pins')
export const getPin = (pinId: string) => call<PinDetail>(`/api/pins/${id(pinId)}`)
export const saveNote = (pinId: string, note: string) => send<Pin>(`/api/pins/${id(pinId)}`, { note }, 'PATCH')
export const unpin = (pinId: string) => call<void>(`/api/pins/${id(pinId)}`, { method: 'DELETE' })

export async function confirmGithub(key: string, username: string, force = false): Promise<{ job_id: string } | { conflict: string }> {
  const res = await fetch(`/api/profiles/${id(key)}/github`, {
    method: 'POST',
    headers: { 'content-type': 'application/json', 'x-requested-with': 'profile-scout' },
    body: JSON.stringify({ username, force }),
  }).catch(() => {
    throw new ApiError("Can't reach the server. Check your connection and try again.")
  })
  const body = await res.json().catch(() => null)
  if (res.status === 409 && body?.detail === 'conflict') return { conflict: body.linkedin_url as string }
  if (res.status === 401) throw new AuthError(typeof body?.detail === 'string' ? body.detail : 'Log in first')
  if (res.status === 409) throw new ApiError('Already adding a GitHub to this profile. Wait for it to finish.')
  if (!res.ok) throw new ApiError(typeof body?.detail === 'string' ? body.detail : `Request failed (${res.status})`)
  return body as { job_id: string }
}
export const confirmLinkedin = (key: string, url: string) => send<{ job_id: string }>(`/api/profiles/${id(key)}/linkedin`, { url })
export const removeGithub = (key: string) => call<Profile>(`/api/profiles/${id(key)}/github/remove`, { method: 'POST' })
export const setGithubHidden = (key: string, username: string, hidden: boolean) =>
  send<Profile>(`/api/profiles/${id(key)}/hidden`, { username, hidden })

export async function pollProfile(jobId: string, onUpdate: (j: Job) => void) {
  for (;;) {
    const job = await call<Job>(`/api/profiles/${encodeURIComponent(jobId)}`)
    onUpdate(job)
    if (job.status !== 'running') return job
    await sleep(2000)
  }
}
