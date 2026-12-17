import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { AuthScreen } from './AuthScreen'

let fetchMock: ReturnType<typeof vi.fn>

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
const sentBody = () => JSON.parse((fetchMock.mock.calls[0][1] as RequestInit).body as string)

beforeEach(() => {
  fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => vi.unstubAllGlobals())

describe('AuthScreen', () => {
  test('sign-up asks only for the email and says to check it', async () => {
    fetchMock.mockResolvedValue(json(202, { detail: 'Check your email for a link.' }))
    render(<AuthScreen mode="register" onMode={() => {}} onIn={() => {}} />)
    expect(screen.queryByLabelText(/password/i)).toBeNull()
    await userEvent.type(screen.getByLabelText(/work email/i), 'ada@hclguvi.com{Enter}')
    expect(sentBody()).toEqual({ email: 'ada@hclguvi.com' })
    expect(await screen.findByText('Check your email')).toBeTruthy()
  })

  test('the verify link page sets the password and logs in', async () => {
    fetchMock.mockResolvedValue(json(200, { email: 'ada@hclguvi.com' }))
    const onIn = vi.fn()
    render(<AuthScreen mode="verify" linkToken="tok" onMode={() => {}} onIn={onIn} />)
    expect(screen.queryByLabelText(/work email/i)).toBeNull()
    await userEvent.type(screen.getByLabelText(/new password/i), 'correct horse battery{Enter}')
    expect(fetchMock.mock.calls[0][0]).toBe('/api/auth/verify')
    expect(sentBody()).toEqual({ token: 'tok', password: 'correct horse battery' })
    expect(onIn).toHaveBeenCalledWith('ada@hclguvi.com')
  })

  test('shows the server error', async () => {
    fetchMock.mockResolvedValue(json(401, { detail: 'Wrong email or password.' }))
    render(<AuthScreen mode="login" onMode={() => {}} onIn={() => {}} />)
    await userEvent.type(screen.getByLabelText(/work email/i), 'ada@hclguvi.com')
    await userEvent.type(screen.getByLabelText(/^password/i), 'nope nope nope{Enter}')
    expect((await screen.findByRole('alert')).textContent).toBe('Wrong email or password.')
  })
})
