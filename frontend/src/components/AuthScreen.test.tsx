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
  test('sign-up takes email and password and logs straight in', async () => {
    fetchMock.mockResolvedValue(json(200, { email: 'ada@hclguvi.com' }))
    const onIn = vi.fn()
    render(<AuthScreen mode="register" onMode={() => {}} onIn={onIn} />)
    await userEvent.type(screen.getByLabelText(/work email/i), 'ada@hclguvi.com')
    await userEvent.type(screen.getByLabelText(/new password/i), 'correct horse battery')
    await userEvent.type(screen.getByLabelText(/retype password/i), 'correct horse battery{Enter}')
    expect(fetchMock.mock.calls[0][0]).toBe('/api/auth/register')
    expect(sentBody()).toEqual({ email: 'ada@hclguvi.com', password: 'correct horse battery' })
    expect(onIn).toHaveBeenCalledWith('ada@hclguvi.com')
  })

  test('mismatched passwords are stopped before sending', async () => {
    render(<AuthScreen mode="register" onMode={() => {}} onIn={() => {}} />)
    await userEvent.type(screen.getByLabelText(/work email/i), 'ada@hclguvi.com')
    await userEvent.type(screen.getByLabelText(/new password/i), 'correct horse battery')
    await userEvent.type(screen.getByLabelText(/retype password/i), 'correct horse batteyr{Enter}')
    expect((await screen.findByRole('alert')).textContent).toBe("Passwords don't match.")
    expect(fetchMock).not.toHaveBeenCalled()
  })

  test('the reset link page sets the password and logs in', async () => {
    fetchMock.mockResolvedValue(json(200, { email: 'ada@hclguvi.com' }))
    const onIn = vi.fn()
    render(<AuthScreen mode="reset" linkToken="tok" onMode={() => {}} onIn={onIn} />)
    expect(screen.queryByLabelText(/work email/i)).toBeNull()
    await userEvent.type(screen.getByLabelText(/new password/i), 'correct horse battery')
    await userEvent.type(screen.getByLabelText(/retype password/i), 'correct horse battery{Enter}')
    expect(fetchMock.mock.calls[0][0]).toBe('/api/auth/reset')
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
