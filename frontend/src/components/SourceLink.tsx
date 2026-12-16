import { ArrowUpRight } from './icons'

export const hostOf = (url: string) => {
  try {
    return new URL(url).host.replace(/^www\./, '')
  } catch {
    return url
  }
}

export function SourceLink({ url }: { url: string }) {
  if (!/^https?:\/\//.test(url)) {
    return <span className="font-mono text-[11px] text-muted">LinkedIn PDF</span>
  }
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      className="inline-flex items-center gap-0.5 font-mono text-[11px] text-muted underline-offset-2 transition-colors hover:text-glow hover:underline"
    >
      {hostOf(url)}
      <ArrowUpRight width={11} height={11} />
    </a>
  )
}
