import { useState, type ReactNode } from 'react'
import type { Analysis, Point, Profile, Sourced } from '../types'
import { removeGithub } from '../api'
import { profileText } from '../copyText'
import { Avatar } from './Avatar'
import { PossibleGithub } from './PossibleGithub'
import { PossibleLinkedin } from './PossibleLinkedin'
import { ArrowUpRight, Download, Spinner } from './icons'
import { SourceLink, hostOf } from './SourceLink'

const PLATFORM: Record<string, string> = {
  'leetcode.com': 'LeetCode',
  'hackerrank.com': 'HackerRank',
  'codeforces.com': 'Codeforces',
  'codechef.com': 'CodeChef',
  'kaggle.com': 'Kaggle',
  'stackoverflow.com': 'Stack Overflow',
}

const span = (start: string | null, end: string | null) => (start && end ? `${start} – ${end}` : (start ?? end))

const month = (iso: string) => new Date(iso).toLocaleDateString('en-IN', { month: 'short', year: 'numeric' })

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-2xl border border-line bg-panel/80 p-6">
      <h3 className="mb-4 text-sm font-semibold tracking-wide text-soft">{title}</h3>
      {children}
    </section>
  )
}

function OutLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="inline-flex items-center gap-1 font-medium text-ink underline decoration-line-strong underline-offset-4 transition-colors hover:text-glow hover:decoration-glow"
    >
      {children}
      <ArrowUpRight width={13} height={13} />
    </a>
  )
}

function groupBySource(items: Sourced[]) {
  const groups = new Map<string, string[]>()
  for (const s of items) groups.set(s.source_url, [...(groups.get(s.source_url) ?? []), s.value])
  return [...groups]
}

const PROOF: Record<string, string> = {
  'you-provided': 'You gave this',
  picked: 'You picked this account',
  'self-linked': 'Linked by them',
  'links-back': 'Links back to them',
  'same-email': 'Same email',
  'search-match': 'Search match',
  verified: 'Verified',
}

function Proof({ by }: { by: string }) {
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs ${by === 'search-match' ? 'bg-skip/10 text-skip' : 'bg-done/10 text-done'}`}>
      {PROOF[by] ?? by}
    </span>
  )
}

function Points({ title, items, dot }: { title: string; items: Point[]; dot: string }) {
  if (items.length === 0) return null
  return (
    <div>
      <h4 className="mb-3 text-xs font-semibold tracking-wide text-muted uppercase">{title}</h4>
      <ul className="flex flex-col gap-3">
        {items.map((x, i) => (
          <li key={i} className="grid grid-cols-[auto_1fr] gap-x-2.5">
            <span className={`mt-2 size-1.5 rounded-full ${dot}`} />
            <span className="font-medium">{x.text}</span>
            <span className="col-start-2 flex flex-wrap items-baseline gap-x-3 text-sm text-soft">
              {x.evidence}
              <SourceLink url={x.source_url} />
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function StrengthsGaps({ a }: { a: Analysis }) {
  return (
    <Section title="Strengths & gaps">
      <p className="mb-5 flex flex-wrap items-center gap-3 text-sm text-soft">
        <span className="rounded-full bg-glow/15 px-2.5 py-0.5 text-xs font-semibold text-glow">{a.level}</span>
        {a.level_reason}
      </p>
      <div className="grid gap-6 sm:grid-cols-2">
        <Points title="Strong in" items={a.strengths} dot="bg-done" />
        <Points title="Gaps" items={a.gaps} dot="bg-skip" />
      </div>
      {(a.unclear.length > 0 || a.pitch_areas.length > 0) && (
        <div className="mt-5 flex flex-col gap-3 border-t border-line pt-4 text-sm">
          {a.unclear.length > 0 && <p className="text-muted">Not enough data to judge: {a.unclear.join(', ')}</p>}
          {a.pitch_areas.length > 0 && (
            <p className="flex flex-wrap items-center gap-2 text-soft">
              Pitch areas
              {a.pitch_areas.map((x) => (
                <span key={x} className="rounded-full border border-line-strong px-2.5 py-0.5 text-xs text-ink">
                  {x}
                </span>
              ))}
            </p>
          )}
        </div>
      )}
    </Section>
  )
}

function CopySummary({ profile }: { profile: Profile }) {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle')
  async function copy() {
    try {
      await navigator.clipboard.writeText(profileText(profile))
      setState('copied')
    } catch {
      setState('failed')
    }
    setTimeout(() => setState('idle'), 2000)
  }
  return (
    <button
      type="button"
      onClick={() => void copy()}
      className="rounded-full border border-white/25 bg-night/40 px-4 py-2.5 text-sm font-medium text-ink transition-colors hover:border-white/50"
    >
      {state === 'copied' ? 'Copied' : state === 'failed' ? "Couldn't copy" : 'Copy summary'}
    </button>
  )
}

function DownloadPdf({ profile }: { profile: Profile }) {
  const [state, setState] = useState<'idle' | 'busy' | 'error'>('idle')
  const save = async () => {
    setState('busy')
    try {
      const { downloadProfilePdf } = await import('../pdf/ProfilePdf')
      await downloadProfilePdf(profile)
      setState('idle')
    } catch {
      setState('error')
    }
  }
  return (
    <button
      type="button"
      onClick={save}
      disabled={state === 'busy'}
      className="inline-flex items-center gap-2 rounded-full bg-electric px-4 py-2.5 text-sm font-medium text-white shadow-[0_8px_30px_-8px_rgb(59_102_255/0.7)] transition-[transform,box-shadow] duration-300 ease-out-expo hover:-translate-y-px hover:shadow-[0_12px_36px_-8px_rgb(59_102_255/0.9)] disabled:translate-y-0 disabled:opacity-60"
    >
      {state === 'busy' ? <Spinner /> : <Download />}
      {state === 'busy' ? 'Preparing PDF…' : state === 'error' ? "Couldn't make the PDF, try again" : 'Download PDF'}
    </button>
  )
}

type Props = { profile: Profile; onNewSearch: () => void; actions?: ReactNode; profileKey?: string; onProfileChange?: (p: Profile) => void }

export function ProfileView({ profile: p, onNewSearch, actions, profileKey, onProfileChange }: Props) {
  const [removeError, setRemoveError] = useState<string | null>(null)
  async function remove() {
    if (!profileKey || !onProfileChange) return
    setRemoveError(null)
    try {
      onProfileChange(await removeGithub(profileKey))
    } catch (e) {
      setRemoveError(e instanceof Error ? e.message : 'Something went wrong. Try again.')
    }
  }
  const links = [
    p.linkedin_url && { label: 'LinkedIn', url: p.linkedin_url, via: p.linkedin_via },
    p.github_url && { label: 'GitHub', url: p.github_url },
    p.portfolio_url && { label: 'Portfolio', url: p.portfolio_url },
  ].filter(Boolean) as { label: string; url: string; via?: string | null }[]
  const provided = p.email_provided && p.email_provided !== p.email?.value ? p.email_provided : null
  const contacts = [p.location, p.email, p.phone].filter(Boolean) as Sourced[]

  return (
    <article className="enter flex flex-col gap-4">
      <header className="glow-card relative overflow-hidden rounded-[28px] px-7 py-9 sm:px-10">
        <div className="flex flex-wrap items-start justify-between gap-6">
          <div className="max-w-2xl">
            <div className="flex items-center gap-5">
              <Avatar name={p.name} url={p.photo_url} className="size-20 text-2xl" />
              <h2 className="text-4xl font-semibold tracking-[-0.03em] text-balance sm:text-5xl">{p.name}</h2>
            </div>
            {p.headline && (
              <p className="mt-3 text-lg text-soft">
                {p.headline.value} <SourceLink url={p.headline.source_url} />
              </p>
            )}
            {(contacts.length > 0 || provided) && (
              <ul className="mt-4 flex flex-wrap gap-x-5 gap-y-1.5 text-[15px] text-ink">
                {contacts.map((c) => (
                  <li key={c.value} className="flex items-baseline gap-1.5">
                    {c.value} <SourceLink url={c.source_url} />
                  </li>
                ))}
                {provided && (
                  <li className="flex items-baseline gap-1.5">
                    {provided} <span className="font-mono text-[11px] text-muted">you provided</span>
                  </li>
                )}
              </ul>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <DownloadPdf profile={p} />
            <CopySummary profile={p} />
            {actions}
            <button
              type="button"
              onClick={onNewSearch}
              className="rounded-full border border-white/25 bg-night/40 px-4 py-2.5 text-sm font-medium text-ink transition-colors hover:border-white/50"
            >
              New search
            </button>
          </div>
        </div>
      </header>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <div className="flex flex-col gap-4">
          {p.summary && (
            <Section title="Summary">
              <p className="max-w-[68ch] text-[15px] leading-relaxed whitespace-pre-line text-ink">{p.summary}</p>
            </Section>
          )}
          {p.analysis && <StrengthsGaps a={p.analysis} />}
          {p.experience.length > 0 && (
            <Section title="Experience">
              <ul className="flex flex-col gap-5">
                {p.experience.map((e, i) => (
                  <li key={i} className="grid gap-1">
                    <span className="font-medium">
                      {e.title} <span className="text-soft">at {e.company}</span>
                    </span>
                    <span className="flex flex-wrap items-baseline gap-3 text-sm text-muted">
                      {span(e.start, e.end) && <span className="font-mono text-xs">{span(e.start, e.end)}</span>}
                      <SourceLink url={e.source_url} />
                    </span>
                    {e.description && <p className="max-w-[68ch] text-sm leading-relaxed text-soft">{e.description}</p>}
                  </li>
                ))}
              </ul>
            </Section>
          )}
          {p.education.length > 0 && (
            <Section title="Education">
              <ul className="flex flex-col gap-4">
                {p.education.map((e, i) => (
                  <li key={i} className="grid gap-1">
                    <span className="font-medium">{e.school}</span>
                    {e.degree && <span className="text-sm text-soft">{e.degree}</span>}
                    <span className="flex flex-wrap items-baseline gap-3 text-sm text-muted">
                      {span(e.start, e.end) && <span className="font-mono text-xs">{span(e.start, e.end)}</span>}
                      <SourceLink url={e.source_url} />
                    </span>
                  </li>
                ))}
              </ul>
            </Section>
          )}
          {p.projects.length > 0 && (
            <Section title="Top projects">
              <ul className="flex flex-col divide-y divide-line">
                {p.projects.map((pr) => (
                  <li key={pr.url} className="grid gap-1 py-3.5 first:pt-0 last:pb-0">
                    <span className="flex flex-wrap items-baseline justify-between gap-3">
                      <OutLink href={pr.url}>{pr.name}</OutLink>
                      <span className="font-mono text-xs text-muted">
                        {pr.stars} {pr.stars === 1 ? 'star' : 'stars'} · {month(pr.updated_at)}
                      </span>
                    </span>
                    {pr.description && <p className="text-sm text-soft">{pr.description}</p>}
                    {pr.languages.length > 0 && <span className="text-xs text-muted">{pr.languages.join(', ')}</span>}
                  </li>
                ))}
              </ul>
            </Section>
          )}
        </div>

        <div className="flex flex-col gap-4">
          {p.github && (
            <Section title="GitHub">
              <span className="flex items-baseline justify-between gap-3">
                <OutLink href={p.github.url}>{p.github.username}</OutLink>
                <Proof by={p.github.confirmed_by} />
              </span>
              <p className="mt-2 font-mono text-sm text-ink">
                {p.github.public_repos} repos · {p.github.followers} followers · {p.github.total_stars} stars
              </p>
              {p.github.top_languages.length > 0 && (
                <ul className="mt-3 flex flex-wrap gap-1.5">
                  {p.github.top_languages.map((l) => (
                    <li key={l} className="rounded-full border border-line-strong px-2.5 py-0.5 text-xs text-soft">
                      {l}
                    </li>
                  ))}
                </ul>
              )}
              {p.github.also.length > 0 && (
                <div className="mt-3 grid gap-1">
                  <span className="text-xs text-muted">
                    This person has {p.github.also.length + 1} GitHub accounts. Also theirs:
                  </span>
                  {p.github.also.map((u) => (
                    <OutLink key={u} href={u}>
                      {u.replace(/^https:\/\/github\.com\//, '')}
                    </OutLink>
                  ))}
                </div>
              )}
              <div className="mt-3 flex flex-wrap items-baseline gap-3">
                <SourceLink url={p.github.source_url || p.github.url} />
                {p.github.confirmed_by === 'verified' && profileKey && onProfileChange && (
                  <button type="button" onClick={() => void remove()} className="text-xs text-muted underline underline-offset-4 hover:text-ink">
                    Remove this GitHub
                  </button>
                )}
              </div>
              {removeError && (
                <p role="alert" className="mt-2 text-xs text-skip">
                  {removeError}
                </p>
              )}
            </Section>
          )}
          {!p.linkedin_url && (
            <Section title="Possible LinkedIn">
              <PossibleLinkedin profile={p} profileKey={profileKey} onProfileChange={onProfileChange} />
            </Section>
          )}
          {!p.github && (
            <Section title="Possible GitHub">
              <PossibleGithub profile={p} profileKey={profileKey} onProfileChange={onProfileChange} />
            </Section>
          )}
          {links.length > 0 && (
            <Section title="Links">
              <ul className="flex flex-col gap-2.5">
                {links.map((l) => (
                  <li key={l.label} className="flex items-baseline justify-between gap-3">
                    <span className="flex items-baseline gap-2">
                      <OutLink href={l.url}>{l.label}</OutLink>
                      {l.via && <span className="text-xs text-muted">{l.via}</span>}
                    </span>
                    <span className="truncate font-mono text-xs text-muted">{hostOf(l.url)}</span>
                  </li>
                ))}
              </ul>
            </Section>
          )}
          {p.skills.length > 0 && (
            <Section title="Skills">
              <div className="flex flex-col gap-4">
                {groupBySource(p.skills).map(([source, values]) => (
                  <div key={source} className="grid gap-2">
                    <ul className="flex flex-wrap gap-1.5">
                      {values.map((v) => (
                        <li key={v} className="rounded-full bg-white/8 px-2.5 py-1 text-sm text-ink">
                          {v}
                        </li>
                      ))}
                    </ul>
                    <SourceLink url={source} />
                  </div>
                ))}
              </div>
            </Section>
          )}
          {p.other_links.length > 0 && (
            <Section title="Coding profiles">
              <ul className="flex flex-col gap-3">
                {p.other_links.map((l) => (
                  <li key={l.url} className="grid gap-1">
                    <span className="flex items-baseline justify-between gap-3">
                      <OutLink href={l.url}>{PLATFORM[l.platform] ?? l.platform}</OutLink>
                      <Proof by={l.confirmed_by} />
                    </span>
                    <SourceLink url={l.source_url} />
                  </li>
                ))}
              </ul>
            </Section>
          )}
        </div>
      </div>

      {p.sources.length > 0 && (
        <Section title="Sources">
          <ul className="grid gap-1.5 sm:grid-cols-2">
            {p.sources.map((s) => (
              <li key={s} className="truncate">
                <a href={s} target="_blank" rel="noreferrer" className="font-mono text-xs text-muted hover:text-glow">
                  {s.replace(/^https?:\/\/(www\.)?/, '')}
                </a>
              </li>
            ))}
          </ul>
        </Section>
      )}
      {p.notes.length > 0 && (
        <Section title="Notes">
          <ul className="flex flex-col gap-1.5 text-sm text-soft">
            {p.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </Section>
      )}
    </article>
  )
}
