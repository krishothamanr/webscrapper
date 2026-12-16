import { Plus } from './icons'

export function Thinking({ label }: { label: string }) {
  return (
    <p role="status" aria-live="polite" className="inline-flex items-center gap-3 text-[17px] font-medium">
      <Plus width={20} height={20} strokeWidth={2.2} className="twirl text-ink" />
      <span key={label} className="shimmer enter">
        {label}
      </span>
    </p>
  )
}
