import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AuthError,
  findCandidates,
  getPin,
  getSearch,
  logout,
  me,
  parseQuery,
  pinProfile,
  pollProfile,
  startDocument,
  startProfile,
  wake,
  type Started,
} from './api'
import { AuthScreen, type AuthMode } from './components/AuthScreen'
import { Backdrop } from './components/Backdrop'
import { CandidateList } from './components/CandidateList'
import { HistoryList } from './components/HistoryList'
import { Landing } from './components/Landing'
import { PinnedList } from './components/PinnedList'
import { Chevron, Mark } from './components/icons'
import { ProfileView } from './components/ProfileView'
import { ProgressSteps } from './components/ProgressSteps'
import { SearchForm } from './components/SearchForm'
import { Sidebar, type Tab } from './components/Sidebar'
import { Thinking } from './components/Thinking'
import { WakeBanner, type ServerState } from './components/WakeBanner'
import { shouldAutoBuild } from './lib'
import type { Candidate, Job, LookupRequest, Profile, SavedProfile } from './types'

type Screen = 'checking' | 'landing' | 'auth' | 'form' | 'candidates' | 'building' | 'profile' | 'history' | 'pinned'
type View = { profile: Profile; from: 'search' | 'history' | 'pinned'; saved?: SavedProfile; pinId?: string; key?: string }

const BACK = { search: 'Back to results', history: 'Back to history', pinned: 'Back to pinned' } as const

function linkFromUrl(): { mode: 'reset'; token: string } | null {
  const path = window.location.pathname.replace(/\/+$/, '')
  const token = new URLSearchParams(window.location.search).get('token')
  return token && path === '/reset' ? { mode: 'reset', token } : null
}
type Stage = 'reading' | 'searching' | null

const FROM_PDF: Candidate = { id: 'document', name: 'Reading the PDF', why: 'From the uploaded PDF', pinned: true }


const LINKS = { github_url: 'GitHub link', linkedin_url: 'LinkedIn link', portfolio_url: 'Portfolio link' } as const

function Understood({ req }: { req: LookupRequest }) {
  const parts = [
    req.name,
    req.email,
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
  const [screen, setScreen] = useState<Screen>('checking')
  const [user, setUser] = useState<string | null>(null)
  const [authMode, setAuthMode] = useState<AuthMode>('login')
  const [linkToken, setLinkToken] = useState<string>()
  const [notice, setNotice] = useState<string | null>(null)
  const [searchId, setSearchId] = useState('')
  const [view, setView] = useState<View | null>(null)
  const [pinning, setPinning] = useState(false)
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
    const link = linkFromUrl()
    if (link) window.history.replaceState(null, '', '/')
    if (link) {
      setLinkToken(link.token)
      setAuthMode(link.mode)
      setScreen('auth')
      return
    }
    me().then(
      (u) => signedIn(u.email),
      () => setScreen('landing'),
    )
  }, [])

  useEffect(() => {
    if (screen !== 'profile') return
    function onKey(e: KeyboardEvent) {
      if (e.key !== 'Backspace' || e.altKey || e.ctrlKey || e.metaKey) return
      if (e.target instanceof Element && e.target.closest('input, textarea, select, [contenteditable]')) return
      e.preventDefault()
      back()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  function signedIn(email: string) {
    setUser(email)
    setNotice(null)
    setLinkToken(undefined)
    setScreen('form')
  }

  function signedOut(message: string | null = null) {
    run.current++
    setUser(null)
    setCandidates([])
    setView(null)
    setNotice(message)
    setAuthMode('login')
    setScreen(message ? 'auth' : 'landing')
  }

  function openAuth(mode: AuthMode) {
    setNotice(null)
    setAuthMode(mode)
    setScreen('auth')
  }

  async function logOut() {
    await logout().catch(() => {})
    signedOut()
  }

  function back() {
    if (view?.from === 'search') setScreen(hasResults ? 'candidates' : 'form')
    else setScreen(view?.from ?? 'form')
  }

  const onError = useCallback((e: unknown) => {
    if (e instanceof AuthError) signedOut('Your login ran out. Log in again.')
    else setError(e instanceof Error ? e.message : 'Something went wrong. Try again.')
  }, [])

  function fail(e: unknown, back: Screen) {
    if (e instanceof AuthError) {
      signedOut('Your login ran out. Log in again.')
      return
    }
    setError(e instanceof Error ? e.message : 'Something went wrong. Try again.')
    setScreen(back)
  }

  async function build(c: Candidate, start: () => Promise<Started>) {
    const mine = ++run.current
    retry.current = () => void build(c, start)
    setChosen(c)
    setJob(null)
    setError(null)
    setScreen('building')
    try {
      const started = await start()
      const final = await pollProfile(started.job_id, (j) => mine === run.current && setJob(j))
      if (mine !== run.current) return
      if (final.status === 'done' && final.profile) {
        setView({ profile: final.profile, from: 'search', saved: { searchId: started.search_id, key: started.key }, key: started.key })
        setScreen('profile')
      }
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
      const { candidates: found, search_id } = await findCandidates(request)
      setSearchId(search_id)
      setCandidates(found)
      if (shouldAutoBuild(found)) void build(found[0], () => startProfile(request, found[0], search_id))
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

  async function openSaved(load: () => Promise<View>) {
    setError(null)
    try {
      setView(await load())
      setScreen('profile')
    } catch (e) {
      onError(e)
    }
  }

  function openFromHistory(id: string, key: string) {
    void openSaved(async () => {
      const found = (await getSearch(id)).profiles.find((p) => p.key === key)
      if (!found) throw new Error('That profile is gone.')
      return { profile: found.profile, from: 'history', saved: { searchId: id, key }, key }
    })
  }

  function openPin(pinId: string) {
    void openSaved(async () => {
      const pinned = await getPin(pinId)
      return { profile: pinned.profile, from: 'pinned', pinId, key: pinned.key }
    })
  }

  async function pin() {
    if (!view?.saved) return
    setPinning(true)
    try {
      const made = await pinProfile(view.saved)
      setView((v) => v && { ...v, pinId: made.id })
    } catch (e) {
      onError(e)
    } finally {
      setPinning(false)
    }
  }

  const tab: Tab = screen === 'history' || screen === 'pinned' ? screen : screen === 'profile' && view && view.from !== 'search' ? view.from : 'search'

  function goTo(t: Tab) {
    if (t === 'search' && (screen === 'building' || screen === 'form')) return
    run.current++
    setError(null)
    setScreen(t === 'search' ? (hasResults ? 'candidates' : 'form') : t)
  }

  function refine() {
    run.current++
    setError(null)
    setScreen('form')
  }

  return (
    <div className={`flex min-h-dvh flex-col ${user ? 'lg:h-dvh' : ''}`}>
      <Backdrop />
      <WakeBanner state={server} onRetry={boot} />
      <div
        className={`flex flex-1 flex-col ${
          user ? 'lg:m-3 lg:min-h-0 lg:flex-row lg:overflow-hidden lg:rounded-2xl lg:border lg:border-line-strong lg:bg-night/80 lg:shadow-[0_24px_60px_-20px_rgb(0_0_0/0.7)]' : ''
        }`}
      >
      {user ? (
        <Sidebar active={tab} user={user} onTab={goTo} onNewSearch={startOver} onLogOut={() => void logOut()} />
      ) : (
      <div className="border-b border-white/[0.07]">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-5 py-4 sm:px-8">
        <button type="button" onClick={() => setScreen('landing')} className="flex items-center gap-2 text-ink">
          <Mark className="text-glow" />
          <span className="text-[17px] font-semibold tracking-tight">Profile Scout</span>
        </button>
        {screen !== 'checking' && (
          <nav aria-label="Account" className="flex items-center gap-1 sm:gap-3">
            <button type="button" onClick={() => openAuth('login')} className="px-2 py-1.5 text-sm font-medium text-ice transition-colors hover:text-ink">
              Sign in
            </button>
            <button
              type="button"
              onClick={() => openAuth('register')}
              className="group flex items-center gap-1 px-2 py-1.5 text-sm font-medium text-ink transition-colors hover:text-glow"
            >
              Get started
              <Chevron className="size-3.5 -rotate-90 transition-transform duration-300 ease-out-expo group-hover:translate-x-0.5" />
            </button>
          </nav>
        )}
      </header>
      </div>
      )}

      <main
        className={`mx-auto w-full min-w-0 flex-1 px-5 sm:px-8 ${
          user ? 'pt-6 pb-16 lg:overflow-y-auto lg:px-10 lg:pt-10' : screen === 'landing' ? 'max-w-6xl' : 'max-w-6xl pt-6 pb-16'
        }`}
      >
        <div className={user ? 'mx-auto w-full max-w-5xl' : 'contents'}>
        {screen === 'landing' && (
          <Landing
            onStart={(typed) => {
              setText(typed)
              openAuth('register')
            }}
          />
        )}

        {screen === 'auth' && (
          <section className="glow-card enter mx-auto mt-[6vh] max-w-xl rounded-[28px] px-7 py-12 sm:px-12">
            <AuthScreen
              key={authMode}
              mode={authMode}
              linkToken={linkToken}
              notice={notice}
              onMode={(m) => {
                setNotice(null)
                setAuthMode(m)
              }}
              onIn={signedIn}
            />
          </section>
        )}

        {(screen === 'history' || screen === 'pinned') && (
          <section className="glow-soft enter rounded-[28px] border border-line px-6 py-8 sm:px-10">
            {error && (
              <p role="alert" className="mb-4 text-sm text-danger">
                {error}
              </p>
            )}
            {screen === 'history' ? (
              <HistoryList onOpen={openFromHistory} onError={onError} />
            ) : (
              <PinnedList onOpen={openPin} onError={onError} />
            )}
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
            <CandidateList candidates={candidates} onPick={(c) => void build(c, () => startProfile(req, c, searchId))} onRefine={refine} />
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
                    className="rounded-full bg-electric px-4 py-2 text-sm font-medium text-white"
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

        {screen === 'profile' && view && (
          <ProfileView
            profile={view.profile}
            onNewSearch={startOver}
            profileKey={view.key}
            onProfileChange={(profile) => setView((v) => v && { ...v, profile })}
            actions={
              <>
                {view.pinId ? (
                  <span className="rounded-full border border-glow/40 px-4 py-2.5 text-sm font-medium text-glow">Pinned</span>
                ) : (
                  view.saved && (
                    <button
                      type="button"
                      disabled={pinning}
                      onClick={() => void pin()}
                      className="rounded-full bg-electric px-4 py-2.5 text-sm font-medium text-white disabled:opacity-60"
                    >
                      Pin
                    </button>
                  )
                )}
                {(view.from !== 'search' || hasResults) && (
                  <button
                    type="button"
                    onClick={back}
                    className="rounded-full border border-white/25 bg-night/40 px-4 py-2.5 text-sm font-medium text-ink transition-colors hover:border-white/50"
                  >
                    {BACK[view.from]}
                  </button>
                )}
              </>
            }
          />
        )}
        </div>
      </main>
      </div>
    </div>
  )
}
