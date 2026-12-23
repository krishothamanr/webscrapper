type Props = { label: string; value: string; onChange: (v: string) => void }

/** A small search box that filters a list already on screen. */
export function FindBox({ label, value, onChange }: Props) {
  return (
    <input
      type="search"
      aria-label={label}
      placeholder={`${label}…`}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="mt-5 w-full rounded-xl border border-white/15 bg-night/60 px-4 py-2.5 text-sm text-ink placeholder:text-muted focus:border-glow focus:outline-none"
    />
  )
}

/** True when every word typed appears somewhere in the given texts (any case). */
export const matches = (query: string, ...texts: (string | null | undefined)[]) => {
  const hay = texts.filter(Boolean).join(' ').toLowerCase()
  return query.toLowerCase().split(/\s+/).filter(Boolean).every((w) => hay.includes(w))
}
