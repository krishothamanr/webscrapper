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

  test('GitHub found by search is labelled as a search match', () => {
    const profile: Profile = {
      ...minimal,
      github: {
        username: 'ada', url: 'https://github.com/ada', public_repos: 1, followers: 0, total_stars: 0, top_languages: [],
        confirmed_by: 'search-match', source_url: 'https://github.com/ada', also: [],
      },
    }
    render(<ProfileView profile={profile} onNewSearch={() => {}} />)
    expect(screen.getByText('Search match')).toBeTruthy()
  })

  test('Download PDF builds the file for this profile', async () => {
    render(<ProfileView profile={minimal} onNewSearch={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: /download pdf/i }))
    expect(download).toHaveBeenCalledWith(minimal)
  })
})
