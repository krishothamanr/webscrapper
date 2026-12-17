import { useCallback, useEffect, useRef, useState } from 'react'
import { AuthError, findCandidates, parseQuery, pollProfile, startDocument, startProfile, wake } from './api'
import { AccessGate } from './components/AccessGate'
import { CandidateList } from './components/CandidateList'
import { Mark } from './components/icons'
import { ProfileView } from './components/ProfileView'
import { ProgressSteps } from './components/ProgressSteps'
import { SearchForm } from './components/SearchForm'
import { Thinking } from './components/Thinking'
import { WakeBanner, type ServerState } from './components/WakeBanner'
import { shouldAutoBuild } from './lib'
import type { Candidate, Job, LookupRequest } from './types'

type Screen = 'gate' | 'form' | 'candidates' | 'building' | 'profile'
type Stage = 'reading' | 'searching' | null

const FROM_PDF: Candidate = { id: 'document', name: 'Reading the PDF', why: 'From the uploaded PDF', pinned: true }


const LINKS = { github_url: 'GitHub link', linkedin_url: 'LinkedIn link', portfolio_url: 'Portfolio link' } as const

function Understood({ req }: { req: LookupRequest }) {
  const parts = [
    req.name,
    req.company,
    req.city,
    req.role,
    ...Object.entries(LINKS).flatMap(([k, label]) => (req[k as keyof typeof LINKS] ? [label] : [])),
  ].filter(Boolean)
  return (
    <ul className="enter flex flex-wrap justify-center gap-1.5" aria-label="Searching for">
      {parts.map((p) => (
        <li key={p} className="rounded-full border border-white/15 bg-night/50 px-3 py-1 text-sm text-soft">
          {p}
        </li>
      ))}
    </ul>
  )
}

export default function App() {
  const [screen, setScreen] = useState<Screen>(() => (sessionStorage.getItem('accessCode') ? 'form' : 'gate'))
  const [server, setServer] = useState<ServerState>('ready')
  const [text, setText] = useState('')
  const [req, setReq] = useState<LookupRequest>({ name: '' })
  const [pdf, setPdf] = useState<File | null>(null)
  const [candidates, setCandidates] = useState<Candidate[]>([])
  const [chosen, setChosen] = useState<Candidate | null>(null)
  const [job, setJob] = useState<Job | null>(null)
  const [stage, setStage] = useState<Stage>(null)
  const [error, setError] = useState<string | null>(null)
  const run = useRef(0)
  const retry = useRef<() => void>(() => {})
  const hasResults = candidates.length > 0

  const boot = useCallback(() => {
    setServer('ready')
    wake(() => setServer('waking')).then(
      () => setServer('ready'),
      () => setServer('down'),
    )
  }, [])

  useEffect(boot, [boot])

  useEffect(() => {
    if (screen !== 'profile') return
    function onKey(e: KeyboardEvent) {
      if (e.key !== 'Backspace' || e.altKey || e.ctrlKey || e.metaKey) return
      if (e.target instanceof Element && e.target.closest('input, textarea, select, [contenteditable]')) return
      e.preventDefault()
      setScreen(hasResults ? 'candidates' : 'form')
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [screen, hasResults])

  function fail(e: unknown, back: Screen) {
    if (e instanceof AuthError) {
      sessionStorage.removeItem('accessCode')
      setScreen('gate')
      return
    }
    setError(e instanceof Error ? e.message : 'Something went wrong. Try again.')
    setScreen(back)
  }

  async function build(c: Candidate, start: () => Promise<string>) {
    const mine = ++run.current
    retry.current = () => void build(c, start)
    setChosen(c)
    setJob(null)
    setError(null)
    setScreen('building')
    try {
      const id = await start()
      const final = await pollProfile(id, (j) => mine === run.current && setJob(j))
      if (mine !== run.current) return
      if (final.status === 'done' && final.profile) setScreen('profile')
      else setError(final.error ?? 'Something went wrong building this profile. Try again.')
    } catch (e) {
      if (mine === run.current) fail(e, 'building')
    }
  }

  async function search(typed: string, file: File | null) {
    setText(typed)
    setPdf(file)
    setError(null)
    if (file) {
      setCandidates([])
      void build(FROM_PDF, () => startDocument(file))
      return
    }
    setStage('reading')
    try {
      const request = await parseQuery(typed)
      setReq(request)
      setStage('searching')
      const found = await findCandidates(request)
      setCandidates(found)
      if (shouldAutoBuild(found)) void build(found[0], () => startProfile(request, found[0], null))
      else setScreen('candidates')
    } catch (e) {
      fail(e, 'form')
    } finally {
      setStage(null)
    }
  }

  function startOver() {
    run.current++
    setText('')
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
          <section className="glow-card enter relative overflow-hidden rounded-[28px] px-5 pt-14 pb-16 sm:px-12 sm:pt-20 sm:pb-20">
            <div className="mx-auto flex max-w-2xl flex-col items-center text-center">
              <h1 className="text-[2.6rem] leading-[1.05] font-semibold tracking-[-0.035em] text-balance sm:text-6xl">
                Find the person behind the name.
              </h1>
              <p className="mt-4 max-w-lg text-[17px] text-balance text-soft">
                Describe who you're looking for the way you'd say it. Every fact in the profile links to where it was found.
              </p>
              <div className="mt-10 w-full text-left">
                <SearchForm initial={text} initialPdf={pdf} busy={stage !== null} onSubmit={search} />
              </div>
              {stage && (
                <div className="mt-7 flex flex-col items-center gap-3">
                  <Thinking label={stage === 'reading' ? 'Reading your search' : 'Searching LinkedIn, GitHub and the web'} />
                  {stage === 'searching' && <Understood req={req} />}
                </div>
              )}
              {error && (
                <p role="alert" className="mt-6 max-w-md rounded-xl border border-danger/30 bg-night/60 px-4 py-3 text-sm text-danger">
                  {error}
                </p>
              )}
            </div>
          </section>
        )}

        {screen === 'candidates' && (
          <section className="glow-soft enter rounded-[28px] border border-line px-6 py-8 sm:px-10">
            <CandidateList candidates={candidates} onPick={(c) => void build(c, () => startProfile(req, c, null))} onRefine={refine} />
          </section>
        )}

        {screen === 'building' && (
          <section className="glow-soft enter relative overflow-hidden rounded-[28px] border border-line px-6 py-9 sm:px-10">
            <div className="max-w-xl">
              <h2 className="text-3xl font-semibold tracking-[-0.03em]">{chosen?.name}</h2>
              {error ? (
                <p className="mt-2 text-soft">Building the profile stopped.</p>
              ) : (
                <div className="mt-3 flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  <Thinking label={job?.steps.find((s) => s.state === 'running')?.label ?? 'Starting'} />
                  <span className="text-sm text-muted">about half a minute</span>
                </div>
              )}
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
                    onClick={() => retry.current()}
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

        {screen === 'profile' && job?.profile && (
          <ProfileView
            profile={job.profile}
            onNewSearch={startOver}
            actions={
              hasResults && (
                <button
                  type="button"
                  onClick={() => setScreen('candidates')}
                  className="rounded-full border border-white/25 bg-night/40 px-4 py-2.5 text-sm font-medium text-ink transition-colors hover:border-white/50"
                >
                  Back to results
                </button>
              )
            }
          />
        )}
      </main>
    </div>
  )
}
