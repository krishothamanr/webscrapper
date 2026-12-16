import { render, screen } from '@testing-library/react'
import { describe, expect, test } from 'vitest'
import type { Profile } from '../types'
import { ProfileView } from './ProfileView'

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
})
