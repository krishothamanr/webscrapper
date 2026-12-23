import type { Profile } from './types'

/** The profile as plain text, for pasting into chat or email. */
export function profileText(p: Profile): string {
  const head = [p.name, p.headline?.value, p.location?.value].filter(Boolean).join(' · ')
  const contact = [p.email?.value ?? p.email_provided, p.phone?.value].filter(Boolean).join(' · ')
  const links = [
    p.linkedin_url && `LinkedIn: ${p.linkedin_url}`,
    p.github_url && `GitHub: ${p.github_url}`,
    p.portfolio_url && `Portfolio: ${p.portfolio_url}`,
  ].filter(Boolean)
  const a = p.analysis
  const analysis = a
    ? [
        `Level: ${a.level}`,
        a.strengths.length ? `Strengths:\n${a.strengths.map((x) => `- ${x.text}`).join('\n')}` : '',
        a.gaps.length ? `Gaps:\n${a.gaps.map((x) => `- ${x.text}`).join('\n')}` : '',
      ].filter(Boolean)
    : []
  return [head, contact, links.join('\n'), p.summary, ...analysis].filter(Boolean).join('\n\n')
}
