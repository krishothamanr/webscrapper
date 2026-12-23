import { useState } from 'react'
import type { Candidate } from '../types'
import { Avatar } from './Avatar'
import { ArrowRight, Search } from './icons'

const fold = (s: string) =>
  s
    .normalize('NFKD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()

const studied = (c: Candidate) => c.education?.[0]?.school

const latestJob = (c: Candidate) => c.experience?.[0] && `${c.experience[0].title} at ${c.experience[0].company}`

const headlineOf = (c: Candidate) => c.headline || latestJob(c)

const tagOf = (c: Candidate) => (c.from_link ? 'From your link' : c.email_match ? 'Same email' : null)

const haystack = (c: Candidate) =>
  fold(
    [c.name, c.headline, c.location, ...(c.education ?? []).map((e) => e.school), ...(c.experience ?? []).map((e) => e.company)]
      .filter(Boolean)
      .join(' '),
  )

const linksOf = (c: Candidate) =>
  [c.github_url && 'GitHub', c.linkedin_url && 'LinkedIn', c.portfolio_url && 'Portfolio'].filter(Boolean) as string[]

type Props = {
  candidates: Candidate[]
  onPick: (c: Candidate) => void
  onRefine: () => void
}

export function CandidateList({ candidates, onPick, onRefine }: Props) {
  const [query, setQuery] = useState('')

  if (candidates.length === 0) {
    return (
      <div className="flex flex-col items-start gap-5 py-6">
        <h2 className="text-2xl font-semibold tracking-tight">No one found. Add a company, college, city or a link.</h2>
        <button
          type="button"
          onClick={onRefine}
          className="inline-flex items-center gap-2 rounded-full bg-electric py-2.5 pr-4 pl-5 font-medium text-white transition-transform duration-300 ease-out-expo hover:-translate-y-px"
        >
          Refine search
          <ArrowRight />
        </button>
      </div>
    )
  }

  const shown = candidates.filter((c) => haystack(c).includes(fold(query.trim())))
  const firstOther = shown.findIndex((c) => !tagOf(c))
  const divideAt = firstOther > 0 ? firstOther : -1

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight">
            {candidates.length === 1 ? '1 possible match' : `${candidates.length} possible matches`}
          </h2>
          <p className="mt-1 text-sm text-soft">Pick the right person to build their profile.</p>
        </div>
        <button
          type="button"
          onClick={onRefine}
          className="inline-flex items-center gap-1.5 rounded-full border border-white/20 py-2 pr-4 pl-3 text-sm font-medium text-soft transition-colors hover:border-white/40 hover:text-ink"
        >
          <ArrowRight className="rotate-180" />
          Back
        </button>
      </div>

      {candidates.length > 1 && (
        <div className="relative">
          <Search className="pointer-events-none absolute top-1/2 left-4 -translate-y-1/2 text-muted" />
          <input
            type="search"
            aria-label="Filter matches"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by name, company, college or city"
            className="w-full rounded-full border border-white/15 bg-night/60 py-2.5 pr-4 pl-11 text-[15px] text-ink placeholder:text-muted focus:border-glow focus:outline-none"
          />
        </div>
      )}

      <ul className="-mr-2 flex max-h-[min(60vh,560px)] flex-col gap-2 overflow-y-auto pr-2">
        {shown.map((c, i) => (
          <li key={c.id}>
            {i === divideAt && (
              <p className="mt-2 mb-2 border-t border-line pt-3 text-xs font-medium tracking-wide text-muted uppercase">Other people named {c.name}</p>
            )}
            <button
              type="button"
              onClick={() => onPick(c)}
              className="group flex w-full items-start gap-4 rounded-2xl border border-line bg-panel/80 px-5 py-4 text-left transition-[border-color,background-color,box-shadow] duration-300 ease-out-expo hover:border-glow/60 hover:bg-raised hover:shadow-[0_10px_40px_-12px_rgb(59_102_255/0.6)] focus-visible:border-glow"
            >
              <Avatar name={c.name} url={c.photo_url} />
              <span className="grid min-w-0 flex-1 gap-1.5">
                <span className="flex items-baseline justify-between gap-4">
                  <span className="text-lg font-semibold">{c.name}</span>
                  <span className="inline-flex shrink-0 items-center gap-1 text-sm font-medium text-muted transition-colors group-hover:text-glow">
                    Build profile
                    <ArrowRight className="transition-transform duration-300 ease-out-expo group-hover:translate-x-0.5" />
                  </span>
                </span>
                {(headlineOf(c) || c.location) && (
                  <span className="text-[15px] text-soft">{[headlineOf(c), c.location].filter(Boolean).join(' · ')}</span>
                )}
                {studied(c) && <span className="text-[15px] text-soft">Studied at {studied(c)}</span>}
                <span className="text-sm text-muted">{c.why}</span>
                <span className="mt-1 flex flex-wrap gap-1.5">
                  {tagOf(c) && <span className="rounded-full bg-glow/15 px-2.5 py-0.5 text-xs font-medium text-glow">{tagOf(c)}</span>}
                  {linksOf(c).map((l) => (
                    <span key={l} className="rounded-full border border-line-strong px-2.5 py-0.5 text-xs text-soft">
                      {l}
                    </span>
                  ))}
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs ${c.github_url || c.linkedin_github ? 'bg-done/10 text-done' : 'bg-skip/10 text-skip'}`}
                  >
                    {c.github_url || c.linkedin_github ? 'GitHub link found' : 'No GitHub yet'}
                  </span>
                </span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      {shown.length === 0 && <p className="text-sm text-soft">No match for “{query.trim()}”.</p>}
    </div>
  )
}
