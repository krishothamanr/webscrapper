import { Document, Image, Link, Page, StyleSheet, Text, View, pdf } from '@react-pdf/renderer'
import type { ReactNode } from 'react'
import { photoProxyUrl, slug } from '../lib'
import type { Point, Profile } from '../types'

const INK = '#141a2e'
const SOFT = '#4a5372'
const MUTED = '#7a839e'
const LINE = '#dfe3ee'
const BLUE = '#2b55e6'

const s = StyleSheet.create({
  page: { paddingTop: 44, paddingBottom: 56, paddingHorizontal: 48, fontFamily: 'Helvetica', fontSize: 10, color: INK, lineHeight: 1.45 },
  name: { fontFamily: 'Helvetica-Bold', fontSize: 22, letterSpacing: -0.3, lineHeight: 1.15 },
  top: { flexDirection: 'row', alignItems: 'center' },
  photo: { width: 56, height: 56, borderRadius: 28, marginRight: 14, objectFit: 'cover' },
  headline: { fontSize: 11.5, color: SOFT, marginTop: 6 },
  meta: { fontSize: 9.5, color: SOFT, marginTop: 6 },
  links: { flexDirection: 'row', flexWrap: 'wrap', marginTop: 6 },
  link: { color: BLUE, textDecoration: 'none' },
  rule: { height: 2, backgroundColor: BLUE, width: 36, marginTop: 14, marginBottom: 4 },
  section: { marginTop: 14 },
  heading: { fontFamily: 'Helvetica-Bold', fontSize: 8.5, letterSpacing: 1.2, color: MUTED, textTransform: 'uppercase', marginBottom: 6, paddingBottom: 3, borderBottomWidth: 0.6, borderBottomColor: LINE },
  row: { flexDirection: 'row', justifyContent: 'space-between' },
  strong: { fontFamily: 'Helvetica-Bold' },
  small: { fontSize: 9, color: SOFT },
  tiny: { fontSize: 8.5, color: MUTED },
  item: { marginBottom: 7 },
  footer: { position: 'absolute', bottom: 24, left: 48, fontSize: 8, color: MUTED },
})

const PROOF: Record<string, string> = {
  'you-provided': 'You gave this',
  verified: 'Verified',
  'self-linked': 'Linked by them',
  'links-back': 'Links back to them',
  'same-email': 'Same email',
  'search-match': 'Search match',
}

const hostOf = (url: string) => {
  try {
    return new URL(url).host.replace(/^www\./, '')
  } catch {
    return url
  }
}

const span = (start: string | null, end: string | null) => (start || end ? `${start ?? '?'} - ${end ?? 'Present'}` : '')

const join = (parts: (string | null | undefined | false)[]) => parts.filter(Boolean).join('  ·  ')

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <View style={s.section}>
      <Text style={s.heading} minPresenceAhead={40}>
        {title}
      </Text>
      {children}
    </View>
  )
}

function Url({ href, children }: { href: string; children?: ReactNode }) {
  return /^https?:\/\//.test(href) ? (
    <Link src={href} style={s.link}>
      {children ?? hostOf(href)}
    </Link>
  ) : (
    <Text>{children ?? 'LinkedIn PDF'}</Text>
  )
}

function Points({ title, items }: { title: string; items: Point[] }) {
  if (items.length === 0) return null
  return (
    <View style={{ marginTop: 6 }}>
      <Text style={[s.strong, { fontSize: 9.5 }]}>{title}</Text>
      {items.map((x, i) => (
        <View key={i} style={{ marginTop: 3 }} wrap={false}>
          <Text>- {x.text}</Text>
          <Text style={[s.small, { marginLeft: 8 }]}>
            {x.evidence} (<Url href={x.source_url} />)
          </Text>
        </View>
      ))}
    </View>
  )
}

/** `photo` is a data: URL, so the PDF carries the image and still shows it offline. */
export function ProfilePdf({ profile: p, photo }: { profile: Profile; photo?: string }) {
  const links = [
    p.github_url && ['GitHub', p.github_url],
    p.linkedin_url && ['LinkedIn', p.linkedin_url],
    p.portfolio_url && ['Portfolio', p.portfolio_url],
  ].filter(Boolean) as [string, string][]
  const g = p.github
  const a = p.analysis
  const made = new Date().toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })

  return (
    <Document title={`${p.name} - Profile`} author="Profile Scout" creator="Profile Scout">
      <Page size="A4" style={s.page}>
        <View style={s.top}>
          {photo && <Image src={photo} style={s.photo} />}
          <View style={{ flex: 1 }}>
            <Text style={s.name}>{p.name}</Text>
            {p.headline && <Text style={s.headline}>{p.headline.value}</Text>}
          </View>
        </View>
        {(p.location || p.email || p.phone || p.email_provided) && (
          <Text style={s.meta}>
            {join([
              p.location?.value,
              p.email?.value,
              p.email_provided && p.email_provided !== p.email?.value ? `${p.email_provided} (you provided)` : null,
              p.phone?.value,
            ])}
          </Text>
        )}
        {links.length > 0 && (
          <View style={s.links}>
            {links.map(([label, url]) => (
              <Text key={label} style={[s.meta, { marginRight: 14 }]}>
                {label}: <Url href={url}>{url.replace(/^https?:\/\/(www\.)?/, '')}</Url>
              </Text>
            ))}
          </View>
        )}
        <View style={s.rule} />

        {p.summary && (
          <Section title="Summary">
            <Text>{p.summary}</Text>
          </Section>
        )}

        {a && (
          <Section title="Strengths & gaps">
            <Text>
              <Text style={s.strong}>{a.level}</Text>
              <Text style={s.small}>  ·  {a.level_reason}</Text>
            </Text>
            <Points title="Strong in" items={a.strengths} />
            <Points title="Gaps" items={a.gaps} />
            {a.unclear.length > 0 && <Text style={[s.tiny, { marginTop: 6 }]}>Not enough data to judge: {a.unclear.join(', ')}</Text>}
            {a.pitch_areas.length > 0 && (
              <Text style={{ marginTop: 4 }}>
                <Text style={s.strong}>Pitch areas: </Text>
                {a.pitch_areas.join(', ')}
              </Text>
            )}
          </Section>
        )}

        {g && (
          <Section title="GitHub">
            <View style={s.row}>
              <Text>
                <Url href={g.url}>{g.username}</Url>
                {'  '}
                <Text style={s.small}>{join([`${g.public_repos} repos`, `${g.followers} followers`, `${g.total_stars} stars`, g.top_languages.join(', ')])}</Text>
              </Text>
            </View>
            <Text style={s.tiny}>
              {PROOF[g.confirmed_by] ?? g.confirmed_by} ({hostOf(g.source_url || g.url)})
              {g.also.length > 0 ? `  ·  ${g.also.length + 1} GitHub accounts, also: ${g.also.map((u) => u.replace(/^https:\/\/github\.com\//, '')).join(', ')}` : ''}
            </Text>
          </Section>
        )}

        {!g && (p.possible_github ?? []).length > 0 && (
          <Section title="Possible GitHub (unverified)">
            {(p.possible_github ?? []).map((pg) => (
              <Text key={pg.url} style={s.small}>
                <Url href={pg.url}>{pg.username}</Url>
                {'  '}
                {join([`${pg.public_repos} repos`, pg.clues.join(', ')])}
              </Text>
            ))}
          </Section>
        )}

        {p.projects.length > 0 && (
          <Section title="Top projects">
            {p.projects.map((pr) => (
              <View key={pr.url} style={s.item} wrap={false}>
                <View style={s.row}>
                  <Url href={pr.url}>{pr.name}</Url>
                  <Text style={s.tiny}>{join([pr.languages.join(', '), `${pr.stars} stars`])}</Text>
                </View>
                {pr.description && <Text style={s.small}>{pr.description}</Text>}
              </View>
            ))}
          </Section>
        )}

        {p.experience.length > 0 && (
          <Section title="Experience">
            {p.experience.map((e, i) => (
              <View key={i} style={s.item} wrap={false}>
                <View style={s.row}>
                  <Text style={s.strong}>
                    {e.title}
                    <Text style={{ fontFamily: 'Helvetica', color: SOFT }}> at {e.company}</Text>
                  </Text>
                  <Text style={s.tiny}>{span(e.start, e.end)}</Text>
                </View>
                {e.description && <Text style={s.small}>{e.description}</Text>}
              </View>
            ))}
          </Section>
        )}

        {p.education.length > 0 && (
          <Section title="Education">
            {p.education.map((e, i) => (
              <View key={i} style={[s.item, s.row]} wrap={false}>
                <Text>
                  <Text style={s.strong}>{e.school}</Text>
                  {e.degree ? <Text style={{ color: SOFT }}>, {e.degree}</Text> : null}
                </Text>
                <Text style={s.tiny}>{span(e.start, e.end)}</Text>
              </View>
            ))}
          </Section>
        )}

        {p.skills.length > 0 && (
          <Section title="Skills">
            <Text>{p.skills.map((sk) => sk.value).join(', ')}</Text>
          </Section>
        )}

        {p.other_links.length > 0 && (
          <Section title="Coding profiles">
            {p.other_links.map((l) => (
              <Text key={l.url} style={{ marginBottom: 2 }}>
                <Text style={s.strong}>{l.platform}</Text>
                {'  '}
                <Url href={l.url}>{l.url.replace(/^https?:\/\/(www\.)?/, '')}</Url>
                <Text style={s.tiny}>{'  '}{PROOF[l.confirmed_by]}</Text>
              </Text>
            ))}
          </Section>
        )}

        {p.notes.length > 0 && (
          <Section title="Notes">
            {p.notes.map((n) => (
              <Text key={n} style={s.small}>
                {n}
              </Text>
            ))}
          </Section>
        )}

        {p.sources.length > 0 && (
          <View style={s.section}>
            <Text style={s.heading} minPresenceAhead={30}>
              Sources
            </Text>
            {p.sources.map((u) => (
              <Text key={u} style={s.tiny}>
                <Url href={u}>{u}</Url>
              </Text>
            ))}
          </View>
        )}

        <Text style={s.footer} fixed>
          Profile Scout · {made}
        </Text>
      </Page>
    </Document>
  )
}

/** Fetch the photo as a data: URL; a missing or blocked photo just leaves it out of the PDF. */
export async function photoData(url?: string | null): Promise<string | undefined> {
  if (!url) return undefined
  try {
    const r = await fetch(photoProxyUrl(url))
    const blob = await r.blob()
    if (!r.ok || !['image/jpeg', 'image/png'].includes(blob.type)) return undefined
    let bin = ''
    for (const b of new Uint8Array(await blob.arrayBuffer())) bin += String.fromCharCode(b)
    return `data:${blob.type};base64,${btoa(bin)}`
  } catch {
    return undefined
  }
}

export async function downloadProfilePdf(profile: Profile) {
  const blob = await pdf(<ProfilePdf profile={profile} photo={await photoData(profile.photo_url)} />).toBlob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${slug(profile.name)}-profile.pdf`
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 30_000)
}
