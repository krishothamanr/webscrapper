import type { Step } from '../types'
import { Check, Dash, Ring, Spinner } from './icons'

const ICON = {
  pending: <Ring className="text-muted" />,
  running: <Spinner className="text-glow" />,
  done: <Check className="text-done" />,
  skipped: <Dash className="text-skip" />,
}

const STATE_TEXT = { pending: 'Waiting', running: 'Working', done: 'Done', skipped: 'Skipped' }

export function ProgressSteps({ steps }: { steps: Step[] }) {
  return (
    <ol className="flex flex-col gap-1.5">
      {steps.map((s) => (
        <li
          key={s.key}
          aria-current={s.state === 'running' ? 'step' : undefined}
          className={`flex items-start gap-3 rounded-xl px-4 py-3 transition-colors duration-500 ease-out-expo ${s.state === 'running' ? 'glow-soft border border-glow/30' : 'border border-transparent'}`}
        >
          <span className="mt-0.5">{ICON[s.state]}</span>
          <span className="grid gap-0.5">
            <span className={s.state === 'pending' ? 'text-muted' : 'text-ink'}>
              {s.label}
              <span className="sr-only"> ({STATE_TEXT[s.state]})</span>
            </span>
            {s.note && <span className="text-sm text-soft">{s.note}</span>}
          </span>
        </li>
      ))}
    </ol>
  )
}
