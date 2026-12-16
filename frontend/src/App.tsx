import { useCallback, useEffect, useRef, useState } from 'react'
import { AuthError, findCandidates, pollProfile, startProfile, wake } from './api'
import { AccessGate } from './components/AccessGate'
import { CandidateList } from './components/CandidateList'
import { Mark } from './components/icons'
import { ProfileView } from './components/ProfileView'
import { ProgressSteps } from './components/ProgressSteps'
import { SearchForm } from './components/SearchForm'
import { WakeBanner, type ServerState } from './components/WakeBanner'
import { shouldAutoBuild } from './lib'
import type { Candidate, Job, LookupRequest } from './types'

type Screen = 'gate' | 'form' | 'candidates' | 'building' | 'profile'

const TAGS = ['LinkedIn', 'GitHub', 'Portfolio', 'LeetCode', 'Kaggle', 'Stack Overflow']

export default function App() {
  const [screen, setScreen] = useState<Screen>(() => (sessionStorage.getItem('accessCode') ? 'form' : 'gate'))
  const [server, setServer] = useState<ServerState>('ready')
  const [req, setReq] = useState<LookupRequest>({ name: '' })
  const [pdf, setPdf] = useState<File | null>(null)
  const [candidates, setCandidates] = useState<Candidate[]>([])
  const [chosen, setChosen] = useState<Candidate | null>(null)
  const [job, setJob] = useState<Job | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const run = useRef(0)

  const boot = useCallback(() => {
    setServer('ready')
    wake(() => setServer('waking')).then(
      () => setServer('ready'),
      () => setServer('down'),
    )
  }, [])

  useEffect(boot, [boot])

  function fail(e: unknown, back: Screen) {
    if (e instanceof AuthError) {
      sessionStorage.removeItem('accessCode')
      setScreen('gate')
      return
    }
    setError(e instanceof Error ? e.message : 'Something went wrong. Try again.')
    setScreen(back)
  }

  async function build(c: Candidate, request: LookupRequest, file: File | null) {
    const mine = ++run.current
    setChosen(c)
    setJob(null)
    setError(null)
    setScreen('building')
    try {
      const id = await startProfile(request, c, file)
      const final = await pollProfile(id, (j) => mine === run.current && setJob(j))
      if (mine !== run.current) return
      if (final.status === 'done' && final.profile) setScreen('profile')
      else setError(final.error ?? 'Something went wrong building this profile. Try again.')
    } catch (e) {
      if (mine === run.current) fail(e, 'building')
    }
  }

  async function search(request: LookupRequest, file: File | null) {
    setReq(request)
    setPdf(file)
    setError(null)
    setBusy(true)
    try {
      const found = await findCandidates(request)
      setCandidates(found)
      if (shouldAutoBuild(found)) void build(found[0], request, file)
      else setScreen('candidates')
    } catch (e) {
      fail(e, 'form')
    } finally {
      setBusy(false)
    }
  }

  function startOver() {
    run.current++
    setReq({ name: '' })
    setPdf(null)
    setError(null)
    setScreen('form')
  }

  function refine() {
    run.current++
    setError(null)
    setScreen('form')
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <WakeBanner state={server} onRetry={boot} />
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-5 py-5 sm:px-8">
        <button type="button" onClick={screen === 'gate' ? undefined : startOver} className="flex items-center gap-2 text-ink">
          <Mark className="text-glow" />
          <span className="text-[17px] font-semibold tracking-tight">Profile Scout</span>
        </button>
        {screen !== 'gate' && (
          <button
            type="button"
            onClick={() => {
              sessionStorage.removeItem('accessCode')
              run.current++
              setScreen('gate')
            }}
            className="rounded-full border border-white/15 px-3.5 py-1.5 text-sm text-soft transition-colors hover:border-white/35 hover:text-ink"
          >
            Change code
          </button>
        )}
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-5 pb-16 sm:px-8">
        {screen === 'gate' && (
          <section className="glow-card enter rounded-[28px] px-7 py-14 sm:px-12">
            <AccessGate onPass={() => setScreen('form')} />
          </section>
        )}

        {screen === 'form' && (
          <section className="glow-card enter relative overflow-hidden rounded-[28px] px-7 pt-12 pb-14 sm:px-12 sm:pt-16">
            <div className="max-w-xl">
              <ul className="mb-6 flex flex-wrap gap-1.5" aria-label="Searches">
                {TAGS.map((t) => (
                  <li key={t} className="rounded-full border border-white/20 bg-night/30 px-2.5 py-0.5 text-xs font-medium text-soft">
                    {t}
                  </li>
                ))}
              </ul>
              <h1 className="text-[2.6rem] leading-[1.05] font-semibold tracking-[-0.035em] text-balance sm:text-6xl">
                Find the person behind the name.
              </h1>
              <p className="mt-4 max-w-md text-[17px] text-soft">
                A sourced professional profile from a name and a few details. Every fact links to where it was found.
              </p>
              <div className="mt-9">
                <SearchForm initial={req} initialPdf={pdf} busy={busy} onSubmit={search} />
              </div>
              {error && (
                <p role="alert" className="mt-5 max-w-md rounded-xl border border-danger/30 bg-night/60 px-4 py-3 text-sm text-danger">
                  {error}
                </p>
              )}
            </div>
            {busy && <div aria-hidden className="sweep absolute inset-x-0 bottom-0 h-[3px]" />}
          </section>
        )}

        {screen === 'candidates' && (
          <section className="glow-soft enter rounded-[28px] border border-line px-6 py-8 sm:px-10">
            <CandidateList candidates={candidates} onPick={(c) => void build(c, req, pdf)} onRefine={refine} />
          </section>
        )}

        {screen === 'building' && (
          <section className="glow-soft enter relative overflow-hidden rounded-[28px] border border-line px-6 py-9 sm:px-10">
            <div className="max-w-xl">
              <h2 className="text-3xl font-semibold tracking-[-0.03em]">{chosen?.name}</h2>
              <p className="mt-2 text-soft">Building the profile. This takes about half a minute.</p>
              <div className="mt-7">
                <ProgressSteps steps={job?.steps ?? []} />
              </div>
              {error && (
                <div className="mt-6 flex flex-wrap items-center gap-3">
                  <p role="alert" className="text-sm text-danger">
                    {error}
                  </p>
                  <button
                    type="button"
                    onClick={() => chosen && void build(chosen, req, pdf)}
                    className="rounded-full bg-white px-4 py-2 text-sm font-medium text-night"
                  >
                    Try again
                  </button>
                  <button type="button" onClick={refine} className="text-sm text-soft underline underline-offset-4 hover:text-ink">
                    Back to search
                  </button>
                </div>
              )}
            </div>
            {!error && <div aria-hidden className="sweep absolute inset-x-0 bottom-0 h-[3px]" />}
          </section>
        )}

        {screen === 'profile' && job?.profile && <ProfileView profile={job.profile} onNewSearch={startOver} />}
      </main>
    </div>
  )
}
