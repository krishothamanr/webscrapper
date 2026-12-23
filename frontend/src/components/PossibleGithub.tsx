import { useState } from 'react'
import { confirmGithub, pollProfile, setGithubHidden } from '../api'
import type { Profile, Step } from '../types'
import { ArrowUpRight, Spinner } from './icons'

const FAILED = "Couldn't read GitHub right now. Try again later."
const month = (iso: string) => new Date(iso).toLocaleDateString('en-IN', { month: 'short', year: 'numeric' })
const small = 'rounded-full px-3 py-1 text-xs font-medium transition-colors disabled:opacity-50'

type Props = { profile: Profile; profileKey?: string; onProfileChange?: (p: Profile) => void }

/** Possible GitHub accounts, with Yes / No when the profile is saved. Yes adds the GitHub in place and rewrites the summary. */
export function PossibleGithub({ profile: p, profileKey, onProfileChange }: Props) {
  const [busy, setBusy] = useState<string | null>(null)
  const [steps, setSteps] = useState<Step[]>([])
  const [conflict, setConflict] = useState<{ username: string; linkedin: string } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const can = Boolean(profileKey && onProfileChange)
  const hidden = p.hidden_github ?? []
  const shown = (p.possible_github ?? []).filter((g) => !hidden.includes(g.username))

  async function yes(username: string, force = false) {
    if (!profileKey || !onProfileChange) return
    setBusy(username)
    setError(null)
    setConflict(null)
    setSteps([])
    try {
      const started = await confirmGithub(profileKey, username, force)
      if ('conflict' in started) {
        setConflict({ username, linkedin: started.conflict })
        return
      }
      const job = await pollProfile(started.job_id, (j) => setSteps(j.steps))
      if (job.status === 'done' && job.profile) onProfileChange(job.profile)
      else setError(job.error ?? FAILED)
    } catch (e) {
      setError(e instanceof Error ? e.message : FAILED)
    } finally {
      setBusy(null)
    }
  }

  async function hide(username: string, value: boolean) {
    if (!profileKey || !onProfileChange) return
    setError(null)
    try {
      onProfileChange(await setGithubHidden(profileKey, username, value))
    } catch (e) {
      setError(e instanceof Error ? e.message : FAILED)
    }
  }

  async function unhideAll() {
    for (const u of hidden) await hide(u, false)
  }

  return (
    <>
      {shown.length === 0 ? (
        <p className="text-xs text-muted">No possible GitHub found.</p>
      ) : (
        <p className="text-xs text-skip">Unverified. Nothing links these to this person, so check before using.</p>
      )}
      <ul className="mt-3 flex flex-col gap-3">
        {shown.map((g) => (
          <li key={g.url} className="grid gap-1.5">
            <a
              href={g.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex w-fit items-center gap-1 font-medium text-ink underline decoration-line-strong underline-offset-4 hover:text-glow"
            >
              {g.username}
              <ArrowUpRight width={13} height={13} />
            </a>
            <span className="text-xs text-muted">
              {g.public_repos} repos{g.updated_at ? ` · active ${month(g.updated_at)}` : ''} · {g.clues.join(', ')}
            </span>
            {can && busy !== g.username && (
              <span className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy !== null}
                  onClick={() => void yes(g.username)}
                  className={`${small} bg-electric text-white`}
                >
                  Yes, this is their GitHub
                </button>
                <button
                  type="button"
                  disabled={busy !== null}
                  onClick={() => void hide(g.username, true)}
                  className={`${small} border border-white/20 text-soft hover:text-ink`}
                >
                  No
                </button>
              </span>
            )}
            {busy === g.username && (
              <ul className="grid gap-1 text-xs text-soft" aria-live="polite">
                {steps.length === 0 && (
                  <li className="flex items-center gap-1.5">
                    <Spinner width={12} height={12} /> Starting…
                  </li>
                )}
                {steps.map((s) => (
                  <li key={s.key} className={`flex items-center gap-1.5 ${s.state === 'pending' ? 'text-muted' : ''}`}>
                    {s.state === 'running' && <Spinner width={12} height={12} />}
                    {s.label}
                  </li>
                ))}
              </ul>
            )}
            {conflict?.username === g.username && (
              <span className="grid gap-2 rounded-xl border border-skip/40 bg-skip/10 p-3 text-xs text-ink">
                <span>
                  This GitHub links to a different LinkedIn:{' '}
                  <a href={conflict.linkedin} target="_blank" rel="noreferrer" className="underline">
                    {conflict.linkedin.replace(/^https?:\/\//, '')}
                  </a>
                </span>
                <span className="flex gap-2">
                  <button type="button" onClick={() => void yes(g.username, true)} className={`${small} bg-electric text-white`}>
                    Confirm anyway
                  </button>
                  <button type="button" onClick={() => setConflict(null)} className={`${small} border border-white/20 text-soft`}>
                    Cancel
                  </button>
                </span>
              </span>
            )}
          </li>
        ))}
      </ul>
      {error && (
        <p role="alert" className="mt-3 text-xs text-skip">
          {error}
        </p>
      )}
      {can && hidden.length > 0 && (
        <button
          type="button"
          disabled={busy !== null}
          onClick={() => void unhideAll()}
          className="mt-3 text-xs text-muted underline underline-offset-4 hover:text-ink"
        >
          Show {hidden.length} hidden accounts
        </button>
      )}
    </>
  )
}
