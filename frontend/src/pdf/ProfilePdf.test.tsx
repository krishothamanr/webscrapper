import { pdf } from '@react-pdf/renderer'
import { afterEach, describe, expect, test, vi } from 'vitest'
import type { Profile } from '../types'
import { ProfilePdf, downloadProfilePdf, photoData } from './ProfilePdf'

const minimal: Profile = {
  name: 'Ada',
  headline: null,
  location: null,
  email: null,
  phone: null,
  summary: null,
  analysis: null,
  linkedin_url: null,
  github_url: null,
  portfolio_url: null,
  experience: [],
  education: [],
  skills: [],
  github: null,
  projects: [],
  other_links: [],
  sources: [],
  notes: [],
}

const li = 'https://linkedin.com/in/ada'
const full: Profile = {
  name: 'Ada Lovelace',
  headline: { value: 'Software Engineer at Infosys', source_url: li },
  location: { value: 'Chennai', source_url: li },
  email: { value: 'ada@ada.dev', source_url: 'https://ada.dev' },
  phone: { value: '+91 98765 43210', source_url: 'https://ada.dev' },
  summary: 'Ada builds developer tools in Go and Python.',
  analysis: null,
  linkedin_url: li,
  github_url: 'https://github.com/ada',
  portfolio_url: 'https://ada.dev',
  experience: [{ title: 'Software Engineer', company: 'Infosys', start: '2020', end: null, description: 'Built internal tools.', source_url: li }],
  education: [{ school: 'Anna University', degree: 'BE CSE', start: '2016', end: '2020', source_url: li }],
  skills: [
    { value: 'Python', source_url: li },
    { value: 'Go', source_url: 'https://ada.dev' },
  ],
  github: {
    username: 'ada', url: 'https://github.com/ada', public_repos: 17, followers: 10, total_stars: 4, top_languages: ['Python', 'Go'],
    confirmed_by: 'self-linked', source_url: 'https://ada.dev', also: ['https://github.com/ada-old'],
  },
  projects: [{ name: 'PollingTool', description: 'Live polls', languages: ['TypeScript'], stars: 3, url: 'https://github.com/ada/PollingTool', updated_at: '2026-12-05T17:39:53Z' }],
  other_links: [{ platform: 'LeetCode', url: 'https://leetcode.com/u/ada', confirmed_by: 'self-linked', source_url: 'https://github.com/ada' }],
  sources: [li, 'https://github.com/ada', 'https://ada.dev'],
  notes: ['Headline only. Upload the LinkedIn PDF for full history.'],
}

const render = (p: Profile) => pdf(<ProfilePdf profile={p} />).toBlob()

describe('ProfilePdf', () => {
  afterEach(() => vi.restoreAllMocks())

  test('test_pdf_renders_minimal_profile', async () => {
    const blob = await render(minimal)
    expect(blob.size).toBeGreaterThan(0)
    expect(new TextDecoder().decode((await blob.arrayBuffer()).slice(0, 5))).toBe('%PDF-')
  })

  test('test_pdf_renders_full_profile', async () => {
    const [small, big] = await Promise.all([render(minimal), render(full)])
    expect(big.size).toBeGreaterThan(small.size)
  })

  test('test_pdf_includes_strengths_and_gaps', async () => {
    const analysis = {
      level: 'Intermediate' as const,
      level_reason: 'Five years at Infosys',
      strengths: [{ text: 'Go services', evidence: 'Main language across repos', source_url: 'https://github.com/ada' }],
      gaps: [{ text: 'Cloud deployment', evidence: 'No infra or cloud work in jobs or repos', source_url: 'uploaded LinkedIn PDF' }],
      unclear: ['System design'],
      pitch_areas: ['Cloud and DevOps'],
    }
    const [without, withIt] = await Promise.all([render(full), render({ ...full, analysis })])
    expect(withIt.size).toBeGreaterThan(without.size)
  })

  test('photoData leaves the photo out when it cannot be fetched or is not jpeg/png', async () => {
    expect(await photoData(null)).toBeUndefined()
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('blocked')))
    expect(await photoData('https://media.licdn.com/p.jpg')).toBeUndefined()
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('x', { headers: { 'content-type': 'image/webp' } })))
    expect(await photoData('https://media.licdn.com/p.webp')).toBeUndefined()
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('x', { headers: { 'content-type': 'image/jpeg' } })))
    expect(await photoData('https://media.licdn.com/p.jpg')).toBe('data:image/jpeg;base64,eA==')
    vi.unstubAllGlobals()
  })

  test('downloads as <slug>-profile.pdf', async () => {
    const created = vi.fn(() => 'blob:x')
    vi.stubGlobal('URL', { ...URL, createObjectURL: created, revokeObjectURL: vi.fn() })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    await downloadProfilePdf({ ...minimal, name: 'José Núñez R' })
    const a = click.mock.contexts[0] as HTMLAnchorElement
    expect(a.download).toBe('jose-nunez-r-profile.pdf')
    expect(a.href).toBe('blob:x')
    vi.unstubAllGlobals()
  })
})
