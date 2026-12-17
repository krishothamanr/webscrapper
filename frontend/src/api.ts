import type { Candidate, Job, LookupRequest } from './types'

export class AuthError extends Error {}
export class ApiError extends Error {}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

const storedCode = () => sessionStorage.getItem('accessCode') ?? ''

async function call<T>(path: string, init: RequestInit = {}, code = storedCode()): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('x-access-code', code)
  let res: Response
  try {
    res = await fetch(path, { ...init, headers })
  } catch {
    throw new ApiError("Can't reach the server. Check your connection and try again.")
  }
  if (res.status === 401) throw new AuthError('Wrong access code')
  if (!res.ok) {
    const body = await res.json().catch(() => null)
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

export const checkCode = (code: string) =>
  call<void>('/api/check', {}, code).then(
    () => true,
    (e) => {
      if (e instanceof AuthError) return false
      throw e
    },
  )

export const parseQuery = (text: string) =>
  call<LookupRequest>('/api/parse', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ text }),
  })

export const findCandidates = (req: LookupRequest) =>
  call<{ candidates: Candidate[] }>('/api/candidates', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(req),
  }).then((r) => r.candidates)

export function startProfile(req: LookupRequest, c: Candidate, pdf: File | null) {
  const form = new FormData()
  form.set('request', JSON.stringify(req))
  form.set('candidate', JSON.stringify(c))
  if (pdf) form.set('linkedin_pdf', pdf)
  return call<{ job_id: string }>('/api/profiles', { method: 'POST', body: form }).then((r) => r.job_id)
}

export function startDocument(pdf: File) {
  const form = new FormData()
  form.set('document', pdf)
  return call<{ job_id: string }>('/api/documents', { method: 'POST', body: form }).then((r) => r.job_id)
}

export async function pollProfile(jobId: string, onUpdate: (j: Job) => void) {
  for (;;) {
    const job = await call<Job>(`/api/profiles/${encodeURIComponent(jobId)}`)
    onUpdate(job)
    if (job.status !== 'running') return job
    await sleep(2000)
  }
}
