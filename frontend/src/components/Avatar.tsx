import { useState } from 'react'
import { photoProxyUrl } from '../lib'

export const initialsOf = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0])
    .join('')
    .toUpperCase()

type Props = { name: string; url?: string | null; className?: string }

/** Profile photo from LinkedIn or GitHub; the person's initials when there is none or it fails to load. */
export function Avatar({ name, url, className = 'size-12 text-base' }: Props) {
  const [failed, setFailed] = useState<string | null>(null)
  const shared = `${className} shrink-0 rounded-full border border-line-strong`
  if (url && failed !== url) {
    return (
      <img
        src={photoProxyUrl(url)}
        alt={`Photo of ${name}`}
        loading="lazy"
        onError={() => setFailed(url)}
        className={`${shared} bg-raised object-cover`}
      />
    )
  }
  return (
    <span aria-hidden="true" className={`${shared} grid place-items-center bg-raised font-semibold text-soft`}>
      {initialsOf(name)}
    </span>
  )
}
