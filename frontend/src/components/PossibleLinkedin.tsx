import { useState } from 'react'
import { confirmLinkedin, pollProfile } from '../api'
import type { Profile, Step } from '../types'
import { ArrowUpRight, Spinner } from './icons'

const FAILED = "Couldn't read LinkedIn right now. Try again later."
const small = 'rounded-full px-3 py-1 text-xs font-medium transition-colors disabled:opacity-50'

type Props = { profile: Profile; profileKey?: string; onProfileChange?: (p: Profile) => void }

/** LinkedIn people with this name, for a profile with no LinkedIn. Yes reads that LinkedIn into the profile and rewrites the summary. */
export function PossibleLinkedin({ profile: p, profileKey, onProfileChange }: Props) {
  const [busy, setBusy] = useState<string | null>(null)
  const [steps, setSteps] = useState<Step[]>([])
  const [error, setError] = useState<string | null>(null)
  const can = Boolean(profileKey && onProfileChange)
  const people = p.possible_linkedin ?? []

  async function yes(url: string) {
    if (!profileKey || !onProfileChange) return
    setBusy(url)
    setError(null)
    setSteps([])
    try {
      const { job_id } = await confirmLinkedin(profileKey, url)
      const job = await pollProfile(job_id, (j) => setSteps(j.steps))
      if (job.status === 'done' && job.profile) onProfileChange(job.profile)
      else setError(job.error ?? FAILED)
    } catch (e) {
      setError(e instanceof Error ? e.message : FAILED)
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      {people.length === 0 ? (
        <p className="text-xs text-muted">No possible LinkedIn found.</p>
      ) : (
        <p className="text-xs text-skip">Unverified. Nothing links these to this person, so check before using.</p>
      )}
      <ul className="mt-3 flex flex-col gap-3">
        {people.map((l) => (
          <li key={l.url} className="grid gap-1.5">
            <a
              href={l.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex w-fit items-center gap-1 font-medium text-ink underline decoration-line-strong underline-offset-4 hover:text-glow"
            >
              {l.name}
              <ArrowUpRight width={13} height={13} />
            </a>
            <span className="text-xs text-muted">{[l.headline, l.clues.join(', ')].filter(Boolean).join(' · ')}</span>
            {can && busy !== l.url && (
              <button type="button" disabled={busy !== null} onClick={() => void yes(l.url)} className={`${small} w-fit bg-electric text-white`}>
                Yes, this is their LinkedIn
              </button>
            )}
            {busy === l.url && (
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
          </li>
        ))}
      </ul>
      {error && (
        <p role="alert" className="mt-3 text-xs text-skip">
          {error}
        </p>
      )}
    </>
  )
}
