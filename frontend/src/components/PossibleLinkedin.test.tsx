import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import type { Profile } from '../types'
import { ProfileView } from './ProfileView'

const api = vi.hoisted(() => ({ confirmLinkedin: vi.fn(), pollProfile: vi.fn(), confirmGithub: vi.fn(), removeGithub: vi.fn(), setGithubHidden: vi.fn() }))
vi.mock('../api', () => api)
vi.mock('../pdf/ProfilePdf', () => ({ downloadProfilePdf: vi.fn() }))

const SRI = 'https://linkedin.com/in/sridevi-k'
const base: Profile = {
  name: 'Sridevi K', headline: null, location: null, email: null, phone: null, summary: 'Old.', analysis: null,
  linkedin_url: null, github_url: 'https://github.com/sri14', portfolio_url: null, experience: [], education: [], skills: [],
  github: null, possible_github: [], projects: [], other_links: [], sources: [], notes: [],
  possible_linkedin: [{ url: SRI, name: 'Sridevi K', headline: 'Engineer', photo_url: null, clues: ['name', 'city'] }],
}

beforeEach(() => vi.resetAllMocks())

test('Possible LinkedIn lists people and Yes joins the LinkedIn', async () => {
  const joined = { ...base, linkedin_url: SRI, linkedin_via: 'Verified', possible_linkedin: [] }
  api.confirmLinkedin.mockResolvedValue({ job_id: 'j1' })
  api.pollProfile.mockResolvedValue({ id: 'j1', status: 'done', steps: [], profile: joined })
  const onChange = vi.fn()
  render(<ProfileView profile={base} onNewSearch={() => {}} profileKey="k1" onProfileChange={onChange} />)
  expect(screen.getByText('Possible LinkedIn')).toBeTruthy()
  expect(screen.getByRole('link', { name: /Sridevi K/ }).getAttribute('target')).toBe('_blank')
  expect(screen.getByText(/Engineer · name, city/)).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: 'Yes, this is their LinkedIn' }))
  expect(api.confirmLinkedin).toHaveBeenCalledWith('k1', SRI)
  await waitFor(() => expect(onChange).toHaveBeenCalledWith(joined))
})

test('failure shows the LinkedIn message', async () => {
  api.confirmLinkedin.mockResolvedValue({ job_id: 'j1' })
  api.pollProfile.mockResolvedValue({ id: 'j1', status: 'error', steps: [], error: "Couldn't read LinkedIn right now. Try again later." })
  render(<ProfileView profile={base} onNewSearch={() => {}} profileKey="k1" onProfileChange={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Yes, this is their LinkedIn' }))
  expect(await screen.findByText("Couldn't read LinkedIn right now. Try again later.")).toBeTruthy()
})

test('no Possible LinkedIn box when the profile has a LinkedIn', () => {
  render(<ProfileView profile={{ ...base, linkedin_url: SRI }} onNewSearch={() => {}} />)
  expect(screen.queryByText('Possible LinkedIn')).toBeNull()
})
