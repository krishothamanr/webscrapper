import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { ApiError, AuthError, checkCode, findCandidates, pollProfile, startDocument, startProfile, wake } from './api'
import type { Candidate, Job } from './types'

const json = (status: number, body: unknown) =>
  new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })

const store = new Map<string, string>()
let fetchMock: ReturnType<typeof vi.fn>

beforeEach(() => {
  store.clear()
  store.set('accessCode', 'secret-code')
  vi.stubGlobal('sessionStorage', {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => store.set(k, v),
    removeItem: (k: string) => store.delete(k),
  })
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

describe('access code', () => {
  test('sends access code header', async () => {
    fetchMock.mockResolvedValue(json(200, { candidates: [candidate] }))
    const found = await findCandidates({ name: 'Ada Lovelace' })
    expect(found).toEqual([candidate])
    expect(sentHeaders().get('x-access-code')).toBe('secret-code')
  })

  test('401 throws AuthError', async () => {
    fetchMock.mockResolvedValue(json(401, { detail: 'Wrong access code' }))
    await expect(findCandidates({ name: 'Ada Lovelace' })).rejects.toBeInstanceOf(AuthError)
  })

  test('429 throws ApiError with the server detail', async () => {
    fetchMock.mockResolvedValue(json(429, { detail: 'Busy — try again in a minute' }))
    await expect(findCandidates({ name: 'Ada Lovelace' })).rejects.toThrow(new ApiError('Busy — try again in a minute'))
  })

  test('checkCode sends the typed code, not the stored one', async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }))
    expect(await checkCode('typed')).toBe(true)
    expect(sentHeaders().get('x-access-code')).toBe('typed')
  })

  test('checkCode is false on 401', async () => {
    fetchMock.mockResolvedValue(json(401, { detail: 'Wrong access code' }))
    expect(await checkCode('nope')).toBe(false)
  })
})

describe('startProfile', () => {
  test('posts the request, candidate and pdf as a form', async () => {
    fetchMock.mockResolvedValue(json(202, { job_id: 'j1' }))
    const pdf = new File(['%PDF-1.4'], 'cv.pdf', { type: 'application/pdf' })
    expect(await startProfile({ name: 'Ada Lovelace' }, candidate, pdf)).toBe('j1')
    const form = (fetchMock.mock.calls[0][1] as RequestInit).body as FormData
    expect(JSON.parse(form.get('request') as string)).toEqual({ name: 'Ada Lovelace' })
    expect(JSON.parse(form.get('candidate') as string)).toEqual(candidate)
    expect((form.get('linkedin_pdf') as File).name).toBe('cv.pdf')
  })
})

describe('startDocument', () => {
  test('posts the pdf to the documents endpoint', async () => {
    fetchMock.mockResolvedValue(json(202, { job_id: 'j2' }))
    const pdf = new File(['%PDF-1.4'], 'resume.pdf', { type: 'application/pdf' })
    expect(await startDocument(pdf)).toBe('j2')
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
