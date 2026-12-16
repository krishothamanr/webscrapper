import { useId, useState } from 'react'
import type { LookupRequest } from '../types'
import { ArrowRight, Chevron, Search } from './icons'

const MAX_PDF = 5 * 1024 * 1024

type Detail = Exclude<keyof LookupRequest, 'name'>

const DETAILS: { key: Detail; label: string; placeholder: string }[] = [
  { key: 'company', label: 'Company or college', placeholder: 'Zoho, IIT Madras' },
  { key: 'city', label: 'City', placeholder: 'Chennai' },
  { key: 'role', label: 'Role or keywords', placeholder: 'Backend developer, React' },
  { key: 'github_url', label: 'GitHub link', placeholder: 'github.com/username' },
  { key: 'linkedin_url', label: 'LinkedIn link', placeholder: 'linkedin.com/in/username' },
  { key: 'portfolio_url', label: 'Portfolio link', placeholder: 'their-site.dev' },
]

const field =
  'w-full rounded-xl border border-white/15 bg-night/55 px-4 py-2.5 text-[15px] text-ink placeholder:text-muted transition-colors hover:border-white/25 focus:border-glow focus:outline-none'

const pdfProblem = (file: File | null) => {
  if (!file) return null
  if (file.type !== 'application/pdf') return 'LinkedIn upload must be a PDF'
  if (file.size > MAX_PDF) return 'PDF must be 5 MB or smaller'
  return null
}

function clean(values: LookupRequest): LookupRequest {
  const out: LookupRequest = { name: values.name.trim() }
  for (const { key } of DETAILS) {
    const v = values[key]?.trim()
    if (v) out[key] = v
  }
  return out
}

type Props = {
  initial: LookupRequest
  initialPdf: File | null
  busy: boolean
  onSubmit: (req: LookupRequest, pdf: File | null) => void
}

export function SearchForm({ initial, initialPdf, busy, onSubmit }: Props) {
  const id = useId()
  const [values, setValues] = useState<LookupRequest>(initial)
  const [pdf, setPdf] = useState<File | null>(initialPdf)
  const [open, setOpen] = useState(() => Boolean(initialPdf) || DETAILS.some(({ key }) => initial[key]))
  const problem = pdfProblem(pdf)
  const set = (key: keyof LookupRequest, value: string) => setValues((v) => ({ ...v, [key]: value }))

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault()
        if (!problem && !busy) onSubmit(clean(values), pdf)
      }}
    >
      <div>
        <label htmlFor={`${id}-name`} className="mb-2 block text-sm font-medium text-soft">
          Name
        </label>
        <div className="relative">
          <Search width={18} height={18} className="pointer-events-none absolute top-1/2 left-5 -translate-y-1/2 text-muted" />
          <input
            id={`${id}-name`}
            required
            minLength={2}
            maxLength={100}
            autoFocus
            autoComplete="off"
            value={values.name}
            onChange={(e) => set('name', e.target.value)}
            placeholder="Who are you looking for?"
            className="w-full rounded-full border border-white/20 bg-night/60 py-3.5 pr-5 pl-12 text-lg text-ink placeholder:text-muted transition-colors hover:border-white/30 focus:border-glow focus:outline-none"
          />
        </div>
      </div>

      <button
        type="button"
        aria-expanded={open}
        aria-controls={`${id}-details`}
        onClick={() => setOpen((o) => !o)}
        className="inline-flex w-fit items-center gap-1.5 rounded-full px-1 text-sm font-medium text-soft transition-colors hover:text-ink"
      >
        <Chevron className={`transition-transform duration-300 ease-out-expo ${open ? 'rotate-180' : ''}`} />
        {open ? 'Hide details' : 'Add details'}
        {!open && <span className="hidden font-normal text-muted sm:inline">company, city, links, LinkedIn PDF</span>}
      </button>

      {open && (
        <div id={`${id}-details`} className="enter grid gap-3 sm:grid-cols-2">
          {DETAILS.map(({ key, label, placeholder }) => (
            <div key={key}>
              <label htmlFor={`${id}-${key}`} className="mb-1.5 block text-xs font-medium text-soft">
                {label}
              </label>
              <input
                id={`${id}-${key}`}
                inputMode={key.endsWith('_url') ? 'url' : undefined}
                autoComplete="off"
                maxLength={300}
                value={values[key] ?? ''}
                onChange={(e) => set(key, e.target.value)}
                placeholder={placeholder}
                className={field}
              />
            </div>
          ))}
          <div className="sm:col-span-2">
            <label htmlFor={`${id}-pdf`} className="mb-1.5 block text-xs font-medium text-soft">
              LinkedIn PDF <span className="font-normal text-muted">(their profile → More → Save to PDF)</span>
            </label>
            <input
              id={`${id}-pdf`}
              type="file"
              accept="application/pdf"
              aria-describedby={problem ? `${id}-pdf-error` : undefined}
              onChange={(e) => setPdf(e.target.files?.[0] ?? null)}
              className="w-full rounded-xl border border-dashed border-white/20 bg-night/40 px-3 py-2.5 text-sm text-soft file:mr-3 file:rounded-full file:border-0 file:bg-white/10 file:px-3.5 file:py-1.5 file:text-sm file:font-medium file:text-ink hover:file:bg-white/15"
            />
            {problem && (
              <p id={`${id}-pdf-error`} role="alert" className="mt-1.5 text-sm text-danger">
                {problem}
              </p>
            )}
          </div>
        </div>
      )}

      <div className="mt-2">
        <button
          type="submit"
          disabled={busy || Boolean(problem)}
          className="group inline-flex items-center gap-2 rounded-full bg-white py-3 pr-5 pl-6 font-medium text-night shadow-[0_8px_30px_-8px_rgb(138_166_255/0.7)] transition-[transform,box-shadow] duration-300 ease-out-expo hover:-translate-y-px hover:shadow-[0_12px_36px_-8px_rgb(138_166_255/0.9)] disabled:translate-y-0 disabled:opacity-60"
        >
          {busy ? 'Finding matches…' : 'Find matches'}
          <ArrowRight className="transition-transform duration-300 ease-out-expo group-hover:translate-x-0.5" />
        </button>
      </div>
    </form>
  )
}
