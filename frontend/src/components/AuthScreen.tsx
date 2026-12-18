import { useState } from 'react'
import { forgot, login, register, reset } from '../api'
import { ArrowRight } from './icons'

export type AuthMode = 'login' | 'register' | 'forgot' | 'reset'

type Props = { mode: AuthMode; linkToken?: string; notice?: string | null; onMode: (m: AuthMode) => void; onIn: (email: string) => void }

const TITLES: Record<AuthMode, string> = {
  login: 'Log in',
  register: 'Create your account',
  forgot: 'Reset your password',
  reset: 'Choose a new password',
}

const BUTTONS: Record<AuthMode, string> = {
  login: 'Log in',
  register: 'Create account',
  forgot: 'Send reset link',
  reset: 'Save password',
}

const field =
  'rounded-full border border-white/20 bg-night/60 px-5 py-3 text-ink focus:border-glow focus:outline-none'

export function AuthScreen({ mode, linkToken, notice, onMode, onIn }: Props) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [again, setAgain] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [sent, setSent] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const needsEmail = mode !== 'reset'
  const needsPassword = mode !== 'forgot'
  const newPassword = mode === 'register' || mode === 'reset'

  function go(m: AuthMode) {
    setError(null)
    setSent(null)
    onMode(m)
  }

  async function submit() {
    if (newPassword && password !== again) return setError("Passwords don't match.")
    setBusy(true)
    setError(null)
    try {
      if (mode === 'login') onIn((await login(email, password)).email)
      else if (mode === 'register') onIn((await register(email, password)).email)
      else if (mode === 'reset') onIn((await reset(linkToken ?? '', password)).email)
      else setSent((await forgot(email)).detail)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong.')
    } finally {
      setBusy(false)
    }
  }

  if (sent)
    return (
      <div className="flex max-w-sm flex-col gap-3">
        <h1 className="text-4xl font-semibold tracking-[-0.03em]">Check your email</h1>
        <p className="text-soft">
          {sent} It goes to {email.trim()} and works for a limited time. Look in spam if it doesn't show up.
        </p>
        <button type="button" onClick={() => go('login')} className="mt-2 w-fit text-sm text-soft underline underline-offset-4 hover:text-ink">
          Back to log in
        </button>
      </div>
    )

  return (
    <form
      className="flex max-w-sm flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault()
        void submit()
      }}
    >
      <h1 className="text-4xl font-semibold tracking-[-0.03em]">{TITLES[mode]}</h1>
      <p className="mb-3 text-soft">
        {mode === 'register'
          ? 'Only @hclguvi.com email addresses can sign up.'
          : 'For the HCL GUVI team.'}
      </p>
      {notice && (
        <p role="status" className="rounded-xl border border-glow/30 bg-night/60 px-4 py-3 text-sm text-ink">
          {notice}
        </p>
      )}
      {needsEmail && (
        <>
          <label htmlFor="auth-email" className="text-sm font-medium text-soft">
            Work email
          </label>
          <input
            id="auth-email"
            type="email"
            autoComplete="email"
            autoFocus
            required
            maxLength={254}
            placeholder="you@hclguvi.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className={field}
          />
        </>
      )}
      {needsPassword && (
        <>
          <label htmlFor="auth-password" className="text-sm font-medium text-soft">
            {newPassword ? 'New password' : 'Password'}
          </label>
          <input
            id="auth-password"
            type="password"
            autoComplete={newPassword ? 'new-password' : 'current-password'}
            autoFocus={!needsEmail}
            required
            minLength={newPassword ? 10 : undefined}
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className={field}
          />
          {newPassword && <p className="text-xs text-muted">At least 10 characters.</p>}
        </>
      )}
      {newPassword && (
        <>
          <label htmlFor="auth-again" className="text-sm font-medium text-soft">
            Retype password
          </label>
          <input
            id="auth-again"
            type="password"
            autoComplete="new-password"
            required
            maxLength={128}
            value={again}
            onChange={(e) => setAgain(e.target.value)}
            className={field}
          />
        </>
      )}
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={busy}
        className="mt-2 inline-flex w-fit items-center gap-2 rounded-full bg-electric py-3 pr-5 pl-6 font-medium text-white transition-transform duration-300 ease-out-expo hover:-translate-y-px disabled:opacity-60"
      >
        {busy ? 'Please wait…' : BUTTONS[mode]}
        <ArrowRight />
      </button>
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-sm text-soft">
        {mode !== 'login' && (
          <button type="button" onClick={() => go('login')} className="underline underline-offset-4 hover:text-ink">
            Log in instead
          </button>
        )}
        {mode === 'login' && (
          <>
            <button type="button" onClick={() => go('register')} className="underline underline-offset-4 hover:text-ink">
              Create an account
            </button>
            <button type="button" onClick={() => go('forgot')} className="underline underline-offset-4 hover:text-ink">
              Forgot password?
            </button>
          </>
        )}
      </div>
    </form>
  )
}
