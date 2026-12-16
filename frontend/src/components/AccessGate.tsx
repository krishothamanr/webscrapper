import { useState } from 'react'
import { checkCode } from '../api'
import { ArrowRight } from './icons'

export function AccessGate({ onPass }: { onPass: () => void }) {
  const [code, setCode] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit() {
    const typed = code.trim()
    if (!typed) return
    setBusy(true)
    setError(null)
    try {
      if (await checkCode(typed)) {
        sessionStorage.setItem('accessCode', typed)
        onPass()
      } else {
        setError("That code isn't right.")
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form
      className="flex max-w-sm flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault()
        void submit()
      }}
    >
      <h1 className="text-4xl font-semibold tracking-[-0.03em]">Team access</h1>
      <p className="mb-3 text-soft">Enter the access code your team shared with you.</p>
      <label htmlFor="access-code" className="text-sm font-medium text-soft">
        Access code
      </label>
      <input
        id="access-code"
        type="password"
        autoComplete="off"
        autoFocus
        value={code}
        onChange={(e) => setCode(e.target.value)}
        className="rounded-full border border-white/20 bg-night/60 px-5 py-3 text-ink focus:border-glow focus:outline-none"
      />
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={busy || !code.trim()}
        className="mt-2 inline-flex w-fit items-center gap-2 rounded-full bg-white py-3 pr-5 pl-6 font-medium text-night transition-transform duration-300 ease-out-expo hover:-translate-y-px disabled:opacity-60"
      >
        {busy ? 'Checking…' : 'Continue'}
        <ArrowRight />
      </button>
    </form>
  )
}
