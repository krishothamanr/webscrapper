import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { ApiError, AuthError, findCandidates, login, pinProfile, pollProfile, saveNote, startDocument, startProfile, wake } from './api'
import type { Candidate, Job } from './types'

const json = (status: number, body: unknown) =>
  new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })

let fetchMock: ReturnType<typeof vi.fn>

beforeEach(() => {
  fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const sentHeaders = (call = 0) => new Headers((fetchMock.mock.calls[call][1] as RequestInit).headers)

const candidate: Candidate = { id: 'c1', name: 'Ada Lovelace', why: 'Link you provided', pinned: true }

const job = (status: Job['status']): Job => ({ id: 'j1', status, steps: [] })

describe('requests', () => {
  test('mark every call as coming from the app', async () => {
    fetchMock.mockResolvedValue(json(200, { candidates: [candidate], search_id: 's1' }))
    expect(await findCandidates({ name: 'Ada Lovelace' })).toEqual({ candidates: [candidate], search_id: 's1' })
    expect(sentHeaders().get('x-requested-with')).toBe('profile-scout')
    expect(sentHeaders().get('x-access-code')).toBeNull()
  })

  test('401 throws AuthError with the server detail', async () => {
    fetchMock.mockResolvedValue(json(401, { detail: 'Wrong email or password' }))
    await expect(login('a@hclguvi.com', 'x')).rejects.toThrow(new AuthError('Wrong email or password'))
  })

  test('429 throws ApiError with the server detail', async () => {
    fetchMock.mockResolvedValue(json(429, { detail: 'Busy — try again in a minute' }))
    await expect(findCandidates({ name: 'Ada Lovelace' })).rejects.toThrow(new ApiError('Busy — try again in a minute'))
  })

  test('login posts email and password as JSON', async () => {
    fetchMock.mockResolvedValue(json(200, { email: 'ada@hclguvi.com' }))
    expect(await login('ada@hclguvi.com', 'pw')).toEqual({ email: 'ada@hclguvi.com' })
    expect(fetchMock.mock.calls[0][0]).toBe('/api/auth/login')
    expect(JSON.parse((fetchMock.mock.calls[0][1] as RequestInit).body as string)).toEqual({ email: 'ada@hclguvi.com', password: 'pw' })
  })

  test('pinProfile sends the saved search and key', async () => {
    fetchMock.mockResolvedValue(json(201, { id: 'p1' }))
    await pinProfile({ searchId: 's1', key: 'k1' })
    expect(JSON.parse((fetchMock.mock.calls[0][1] as RequestInit).body as string)).toEqual({ search_id: 's1', key: 'k1' })
  })

  test('saveNote patches the pin', async () => {
    fetchMock.mockResolvedValue(json(200, { id: 'p1', note: 'hi' }))
    await saveNote('p/1', 'hi')
    expect(fetchMock.mock.calls[0][0]).toBe('/api/pins/p%2F1')
    expect((fetchMock.mock.calls[0][1] as RequestInit).method).toBe('PATCH')
  })
})

describe('startProfile', () => {
  test('posts the request, candidate, search and pdf as a form', async () => {
    const started = { job_id: 'j1', search_id: 's1', key: 'k1' }
    fetchMock.mockResolvedValue(json(202, started))
    const pdf = new File(['%PDF-1.4'], 'cv.pdf', { type: 'application/pdf' })
    expect(await startProfile({ name: 'Ada Lovelace' }, candidate, 's1', pdf)).toEqual(started)
    const form = (fetchMock.mock.calls[0][1] as RequestInit).body as FormData
    expect(JSON.parse(form.get('request') as string)).toEqual({ name: 'Ada Lovelace' })
    expect(JSON.parse(form.get('candidate') as string)).toEqual(candidate)
    expect(form.get('search_id')).toBe('s1')
    expect((form.get('linkedin_pdf') as File).name).toBe('cv.pdf')
  })
})

describe('startDocument', () => {
  test('posts the pdf to the documents endpoint', async () => {
    fetchMock.mockResolvedValue(json(202, { job_id: 'j2' }))
    const pdf = new File(['%PDF-1.4'], 'resume.pdf', { type: 'application/pdf' })
    expect((await startDocument(pdf)).job_id).toBe('j2')
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/api\/documents$/)
    expect(((fetchMock.mock.calls[0][1] as RequestInit).body as FormData).get('document')).toBeTruthy()
  })
})

describe('pollProfile', () => {
  test('pollProfile stops at done', async () => {
    vi.useFakeTimers()
    fetchMock
      .mockResolvedValueOnce(json(200, job('running')))
      .mockResolvedValueOnce(json(200, job('running')))
      .mockResolvedValueOnce(json(200, job('done')))
    const seen: string[] = []
    const result = pollProfile('j1', (j) => seen.push(j.status))
    await vi.advanceTimersByTimeAsync(4000)
    expect((await result).status).toBe('done')
    expect(seen).toEqual(['running', 'running', 'done'])
    expect(fetchMock).toHaveBeenCalledTimes(3)
    await vi.advanceTimersByTimeAsync(10000)
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })

  test('pollProfile stops at error', async () => {
    fetchMock.mockResolvedValue(json(200, job('error')))
    expect((await pollProfile('j1', () => {})).status).toBe('error')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})

describe('wake', () => {
  test('wake retries until ok', async () => {
    vi.useFakeTimers()
    fetchMock
      .mockRejectedValueOnce(new TypeError('offline'))
      .mockResolvedValueOnce(json(503, undefined))
      .mockResolvedValueOnce(json(200, { ok: true }))
    const onWaiting = vi.fn()
    const done = wake(onWaiting)
    await vi.advanceTimersByTimeAsync(6000)
    await expect(done).resolves.toBeUndefined()
    expect(onWaiting).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledTimes(3)
    expect(fetchMock.mock.calls[0][0]).toBe('/api/health')
  })

  test('wake answers fast without showing the banner', async () => {
    vi.useFakeTimers()
    fetchMock.mockResolvedValue(json(200, { ok: true }))
    const onWaiting = vi.fn()
    await wake(onWaiting)
    await vi.advanceTimersByTimeAsync(5000)
    expect(onWaiting).not.toHaveBeenCalled()
  })

  test('wake gives up after 90 s', async () => {
    vi.useFakeTimers()
    fetchMock.mockResolvedValue(json(503, undefined))
    const done = wake(() => {})
    const settled = expect(done).rejects.toBeInstanceOf(ApiError)
    await vi.advanceTimersByTimeAsync(95000)
    await settled
  })
})


describe('confirmGithub', () => {
  test('returns the conflict LinkedIn on 409 conflict', async () => {
    const { confirmGithub } = await import('./api')
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: 'conflict', linkedin_url: 'https://linkedin.com/in/o' }), { status: 409 })))
    expect(await confirmGithub('k1', 'roshm')).toEqual({ conflict: 'https://linkedin.com/in/o' })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ job_id: 'j1' }), { status: 202 })))
    expect(await confirmGithub('k1', 'roshm', true)).toEqual({ job_id: 'j1' })
    const [url, init] = vi.mocked(fetch).mock.calls[0]!
    expect(url).toBe('/api/profiles/k1/github')
    expect(JSON.parse(init!.body as string)).toEqual({ username: 'roshm', force: true })
    vi.unstubAllGlobals()
  })
})
