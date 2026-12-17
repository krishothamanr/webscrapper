import { useState } from 'react'
import { ArrowUp } from './icons'

const SOURCES = ['LinkedIn', 'GitHub', 'Portfolios', 'Resumes']

export function Landing({ onStart }: { onStart: (text: string) => void }) {
  const [text, setText] = useState('')
  const start = () => onStart(text.trim())

  return (
    <div className="flex min-h-[calc(100dvh-5.5rem)] flex-col">
      <section className="enter mx-auto flex w-full max-w-3xl flex-1 flex-col items-center pt-[12vh] pb-16 text-center">
        <button
          type="button"
          onClick={() => onStart('')}
          className="group inline-flex items-center gap-3 rounded-full border border-white/15 bg-[#0a1238]/60 py-1.5 pr-4 pl-4 text-[13px] text-ice shadow-[0_8px_30px_-12px_rgb(59_102_255/0.6)] backdrop-blur-md transition-colors hover:border-white/30"
        >
          Now reads resumes and LinkedIn PDFs
          <span aria-hidden className="h-3.5 w-px bg-white/20" />
          <span className="font-medium text-ink transition-colors group-hover:text-glow">Try it</span>
        </button>

        <h1 className="mt-8 text-[2.4rem] leading-[1.08] font-normal tracking-[-0.03em] text-ink sm:text-5xl lg:text-[3.5rem]">
          <span className="block">Find anyone's profile.</span>
          <span className="block text-ice">Pitch what they need next.</span>
        </h1>
        <p className="mt-5 max-w-[50ch] text-base leading-relaxed text-ice/85 text-pretty">
          Profile Scout finds their LinkedIn and GitHub from a name and a hint, reads what they've built, and shows you
          their strengths and the skills to pitch.
        </p>

        <form
          className="mt-10 w-full max-w-md"
          onSubmit={(e) => {
            e.preventDefault()
            start()
          }}
        >
          <label htmlFor="landing-search" className="sr-only">
            Who are you looking for?
          </label>
          <div className="flex items-end gap-3 rounded-2xl border border-white/15 bg-[#050a26]/70 p-2.5 pl-4 text-left shadow-[0_24px_60px_-24px_rgb(2_6_40/0.9)] backdrop-blur-md transition-colors focus-within:border-glow/70">
            <textarea
              id="landing-search"
              rows={2}
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  start()
                }
              }}
              placeholder="Start right now. Who are you looking for?"
              className="min-h-12 flex-1 resize-none bg-transparent pt-1 text-sm leading-snug text-ink placeholder:text-ice/55 focus:outline-none"
            />
            <button
              type="submit"
              aria-label="Start searching"
              className="grid size-8 shrink-0 place-items-center rounded-full bg-electric text-white transition-[transform,background-color] duration-300 ease-out-expo hover:scale-105 hover:bg-[#5479ff] active:scale-95"
            >
              <ArrowUp className="size-3.5" />
            </button>
          </div>
        </form>
      </section>

      <div className="flex flex-col items-center gap-5 border-t border-white/[0.07] py-8 sm:flex-row sm:justify-between">
        <p className="max-w-[34ch] text-sm leading-snug text-ice/80 max-sm:text-center">
          Built for the HCL GUVI team. Reads what people share in public.
        </p>
        <ul className="grid grid-cols-2 justify-items-center gap-x-12 gap-y-2 sm:flex" aria-label="Sources">
          {SOURCES.map((s) => (
            <li key={s} className="text-lg font-medium tracking-tight text-ink/75">
              {s}
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
