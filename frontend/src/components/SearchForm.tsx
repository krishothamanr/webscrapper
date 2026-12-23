import { useId, useRef, useState } from 'react'
import { ArrowUp, Close, Paperclip } from './icons'

const MAX_PDF = 5 * 1024 * 1024

const pdfProblem = (file: File | null) => {
  if (!file) return null
  if (file.type !== 'application/pdf') return 'Upload must be a PDF'
  if (file.size > MAX_PDF) return 'PDF must be 5 MB or smaller'
  return null
}

type Props = {
  initial: string
  initialPdf: File | null
  busy: boolean
  onSubmit: (text: string, pdf: File | null) => void
}

export function SearchForm({ initial, initialPdf, busy, onSubmit }: Props) {
  const id = useId()
  const [text, setText] = useState(initial)
  const [pdf, setPdf] = useState<File | null>(initialPdf)
  const fileInput = useRef<HTMLInputElement>(null)
  const problem = pdfProblem(pdf)
  const ready = (text.trim().length >= 2 || pdf !== null) && !problem && !busy

  function send() {
    if (ready) onSubmit(text.trim(), pdf)
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        send()
      }}
    >
      <div className="rounded-[22px] border border-white/15 bg-night/70 p-2 shadow-[0_24px_60px_-20px_rgb(59_102_255/0.55)] backdrop-blur-md transition-colors focus-within:border-glow/70 hover:border-white/25">
        <textarea
          id={`${id}-text`}
          aria-label="Who are you looking for?"
          autoFocus
          rows={2}
          maxLength={500}
          readOnly={busy}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              send()
            }
          }}
          placeholder="Priya Sharma, BTech at SRM, works at Zoho in Chennai"
          className="field-sizing-content block max-h-48 min-h-[3.5rem] w-full resize-none bg-transparent px-3.5 pt-3 text-[17px] leading-relaxed text-ink placeholder:text-muted focus:outline-none focus-visible:outline-none"
        />
        <div className="flex items-center justify-between gap-3 px-1.5 pt-1 pb-0.5">
          <div className="flex min-w-0 items-center gap-2">
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full px-2.5 py-1.5 text-sm text-soft transition-colors hover:bg-white/8 hover:text-ink has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-glow">
              <Paperclip />
              <span className="hidden sm:inline">Resume or LinkedIn PDF</span>
              <input
                ref={fileInput}
                type="file"
                accept="application/pdf"
                aria-label="Attach resume or LinkedIn PDF"
                aria-describedby={problem ? `${id}-pdf-error` : `${id}-pdf-hint`}
                onChange={(e) => setPdf(e.target.files?.[0] ?? null)}
                className="sr-only"
              />
            </label>
            {pdf && (
              <span className="inline-flex min-w-0 items-center gap-1 rounded-full border border-white/15 bg-white/5 py-1 pr-1 pl-3 text-sm text-ink">
                <span className="truncate">{pdf.name}</span>
                <button
                  type="button"
                  aria-label="Remove PDF"
                  onClick={() => {
                    setPdf(null)
                    if (fileInput.current) fileInput.current.value = ''
                  }}
                  className="rounded-full p-1 text-muted transition-colors hover:bg-white/10 hover:text-ink"
                >
                  <Close width={14} height={14} />
                </button>
              </span>
            )}
          </div>
          <button
            type="submit"
            aria-label="Search"
            disabled={!ready}
            className="grid size-10 shrink-0 place-items-center rounded-full bg-electric text-white shadow-[0_6px_20px_-4px_rgb(59_102_255/0.9)] transition-[transform,opacity,box-shadow] duration-300 ease-out-expo hover:-translate-y-px hover:shadow-[0_10px_26px_-4px_rgb(138_166_255/0.95)] disabled:translate-y-0 disabled:opacity-40 disabled:shadow-none"
          >
            <ArrowUp width={18} height={18} strokeWidth={2} />
          </button>
        </div>
      </div>
      {problem ? (
        <p id={`${id}-pdf-error`} role="alert" className="mt-2.5 px-2 text-sm text-danger">
          {problem}
        </p>
      ) : (
        <p id={`${id}-pdf-hint`} className="mt-2.5 px-2 text-xs text-muted">
          {pdf
            ? text.trim()
              ? 'Using the PDF, so the typed text is ignored.'
              : 'We read the PDF and build the profile straight away, no search needed.'
            : 'Start with a name, email or profile link. Add college, company or city if you know them. Or attach their resume or LinkedIn PDF (profile → More → Save to PDF) to skip the search.'}
        </p>
      )}
    </form>
  )
}
