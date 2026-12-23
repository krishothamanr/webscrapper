import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import type { Profile } from '../types'
import { ProfileView } from './ProfileView'

const download = vi.hoisted(() => vi.fn(() => Promise.resolve()))
vi.mock('../pdf/ProfilePdf', () => ({ downloadProfilePdf: download }))

const minimal: Profile = {
  name: 'Ada Lovelace',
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

describe('ProfileView', () => {
  test('minimal profile hides empty sections', () => {
    render(<ProfileView profile={minimal} onNewSearch={() => {}} />)
    expect(screen.getByRole('heading', { name: 'Ada Lovelace' })).toBeTruthy()
    expect(screen.queryByRole('heading', { name: 'Experience' })).toBeNull()
    expect(screen.queryByRole('heading', { name: 'Top projects' })).toBeNull()
  })

  test('projects show their names and source links', () => {
    const profile: Profile = {
      ...minimal,
      projects: [
        { name: 'PollingTool', description: 'live polls', languages: ['TypeScript'], stars: 3, url: 'https://github.com/ada/PollingTool', updated_at: '2026-12-05T17:39:53Z' },
      ],
    }
    render(<ProfileView profile={profile} onNewSearch={() => {}} />)
    expect(screen.getByRole('heading', { name: 'Top projects' })).toBeTruthy()
    const link = screen.getByRole('link', { name: /PollingTool/ })
    expect(link.getAttribute('href')).toBe('https://github.com/ada/PollingTool')
  })

  test('every sourced fact links where it came from', () => {
    const profile: Profile = {
      ...minimal,
      headline: { value: 'Analyst', source_url: 'https://linkedin.com/in/ada' },
      experience: [{ title: 'Analyst', company: 'Babbage & Co', start: '1842', end: null, description: null, source_url: 'uploaded LinkedIn PDF' }],
      notes: ['Headline only. Upload the LinkedIn PDF for full history.'],
    }
    render(<ProfileView profile={profile} onNewSearch={() => {}} />)
    expect(screen.getAllByRole('link', { name: /linkedin\.com/ })[0].getAttribute('href')).toBe('https://linkedin.com/in/ada')
    expect(screen.getByText('LinkedIn PDF')).toBeTruthy()
    expect(screen.getByText('Headline only. Upload the LinkedIn PDF for full history.')).toBeTruthy()
  })

  test('GitHub comes before links and says how it was found', () => {
    const profile: Profile = {
      ...minimal,
      linkedin_url: 'https://linkedin.com/in/ada',
      github_url: 'https://github.com/ada',
      github: {
        username: 'ada', url: 'https://github.com/ada', public_repos: 9, followers: 2, total_stars: 4, top_languages: ['Go'],
        confirmed_by: 'self-linked', source_url: 'https://ada.dev', also: ['https://github.com/ada-old'],
      },
    }
    render(<ProfileView profile={profile} onNewSearch={() => {}} />)
    const headings = screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)
    expect(headings.indexOf('GitHub')).toBeLessThan(headings.indexOf('Links'))
    expect(screen.getByText('Linked by them')).toBeTruthy()
    expect(screen.getByRole('link', { name: /ada\.dev/ }).getAttribute('href')).toBe('https://ada.dev')
    expect(screen.getByRole('link', { name: /ada-old/ }).getAttribute('href')).toBe('https://github.com/ada-old')
  })

  test('GitHub that links back is labelled', () => {
    const profile: Profile = {
      ...minimal,
      github: {
        username: 'ada', url: 'https://github.com/ada', public_repos: 1, followers: 0, total_stars: 0, top_languages: [],
        confirmed_by: 'links-back', source_url: 'https://github.com/ada', also: [],
      },
    }
    render(<ProfileView profile={profile} onNewSearch={() => {}} />)
    expect(screen.getByText('Links back to them')).toBeTruthy()
  })

  test('unverified GitHub accounts show in their own box with clues', () => {
    const profile: Profile = {
      ...minimal,
      possible_github: [{ username: 'ada9', url: 'https://github.com/ada9', public_repos: 4, updated_at: null, clues: ['name', 'city'] }],
    }
    render(<ProfileView profile={profile} onNewSearch={() => {}} />)
    expect(screen.getByText('Possible GitHub')).toBeTruthy()
    expect(screen.getByRole('link', { name: /ada9/ }).getAttribute('href')).toBe('https://github.com/ada9')
    expect(screen.getByText(/4 repos · name, city/)).toBeTruthy()
  })

  test('no GitHub at all still shows Possible GitHub with an empty note', () => {
    render(<ProfileView profile={{ ...minimal, github: null, possible_github: [] }} onNewSearch={() => {}} />)
    expect(screen.getByText('Possible GitHub')).toBeTruthy()
    expect(screen.getByText('No possible GitHub found.')).toBeTruthy()
  })

  test('links show where the LinkedIn came from', () => {
    render(<ProfileView profile={{ ...minimal, linkedin_url: 'https://linkedin.com/in/ada', linkedin_via: 'Linked from their GitHub' }} onNewSearch={() => {}} />)
    expect(screen.getByText('Linked from their GitHub')).toBeTruthy()
  })

  test('strengths and gaps show the level and cite their sources', () => {
    const profile: Profile = {
      ...minimal,
      summary: 'Beginner front-end developer; no backend work yet.',
      analysis: {
        level: 'Beginner',
        level_reason: 'Student with small personal projects',
        strengths: [{ text: 'React front-end', evidence: '4 of 6 repos', source_url: 'https://github.com/ada' }],
        gaps: [{ text: 'Backend and databases', evidence: 'No server code in any repo', source_url: 'https://github.com/ada' }],
        unclear: ['Data structures'],
        pitch_areas: ['Full-stack development'],
      },
    }
    render(<ProfileView profile={profile} onNewSearch={() => {}} />)
    expect(screen.getByRole('heading', { name: 'Strengths & gaps' })).toBeTruthy()
    expect(screen.getByText('Beginner')).toBeTruthy()
    expect(screen.getByText('React front-end')).toBeTruthy()
    expect(screen.getByText('Backend and databases')).toBeTruthy()
    expect(screen.getByText(/Data structures/)).toBeTruthy()
    expect(screen.getByText(/Full-stack development/)).toBeTruthy()
    expect(screen.getAllByRole('link', { name: /github\.com/ })[0].getAttribute('href')).toBe('https://github.com/ada')
  })

  test('no analysis hides the strengths section', () => {
    render(<ProfileView profile={minimal} onNewSearch={() => {}} />)
    expect(screen.queryByRole('heading', { name: 'Strengths & gaps' })).toBeNull()
  })

  test('Download PDF builds the file for this profile', async () => {
    render(<ProfileView profile={minimal} onNewSearch={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /download pdf/i }))
    expect(download).toHaveBeenCalledWith(minimal)
  })
  test('profile shows provided email labelled you provided', () => {
    render(<ProfileView profile={{ ...minimal, email_provided: 'sri@x.dev' }} onNewSearch={() => {}} />)
    expect(screen.getByText('sri@x.dev')).toBeTruthy()
    expect(screen.getByText('you provided')).toBeTruthy()
  })

  test('found email with the same value shows once', () => {
    const email = { value: 'sri@x.dev', source_url: 'https://sri.dev' }
    render(<ProfileView profile={{ ...minimal, email, email_provided: 'sri@x.dev' }} onNewSearch={() => {}} />)
    expect(screen.getAllByText('sri@x.dev')).toHaveLength(1)
    expect(screen.queryByText('you provided')).toBeNull()
  })
})
