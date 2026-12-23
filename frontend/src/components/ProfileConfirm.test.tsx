import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import type { Job, Profile } from '../types'
import { ProfileView } from './ProfileView'

const api = vi.hoisted(() => ({
  confirmGithub: vi.fn(),
  removeGithub: vi.fn(),
  setGithubHidden: vi.fn(),
  pollProfile: vi.fn(),
}))
vi.mock('../api', () => api)
vi.mock('../pdf/ProfilePdf', () => ({ downloadProfilePdf: vi.fn() }))

const gh = (username: string) => ({
  username,
  url: `https://github.com/${username}`,
  public_repos: 3,
  updated_at: null,
  clues: ['Similar name'],
})
const base: Profile = {
  name: 'Roshini M',
  headline: null,
  location: null,
  email: null,
  phone: null,
  summary: 'Old.',
  analysis: null,
  linkedin_url: 'https://linkedin.com/in/r',
  github_url: null,
  portfolio_url: null,
  experience: [],
  education: [],
  skills: [],
  github: null,
  possible_github: [gh('roshm'), gh('roshini2')],
  hidden_github: [],
  projects: [],
  other_links: [],
  sources: [],
  notes: [],
}
const verified: Profile = {
  ...base,
  summary: 'New.',
  possible_github: [],
  github_url: 'https://github.com/roshm',
  github: {
    username: 'roshm',
    url: 'https://github.com/roshm',
    public_repos: 3,
    followers: 1,
    total_stars: 2,
    top_languages: [],
    confirmed_by: 'verified',
    source_url: 'https://github.com/roshm',
    also: [],
  },
}
const step = (label: string, state: 'running' | 'done' | 'pending') => ({ key: 'github' as const, label, state, note: null })

function show(profile: Profile = base) {
  const onChange = vi.fn()
  render(<ProfileView profile={profile} onNewSearch={() => {}} profileKey="k1" onProfileChange={onChange} />)
  return onChange
}

beforeEach(() => vi.resetAllMocks())

describe('confirming a possible GitHub', () => {
  test('Yes shows progress in place, then the profile with Verified', async () => {
    let finish!: (j: Job) => void
    api.confirmGithub.mockResolvedValue({ job_id: 'j1' })
    api.pollProfile.mockImplementation((_id: string, onUpdate: (j: Job) => void) => {
      onUpdate({ id: 'j1', status: 'running', steps: [step('Reading GitHub', 'running')] })
      return new Promise<Job>((r) => (finish = r))
    })
    const onChange = show()
    await userEvent.click(screen.getAllByRole('button', { name: 'Yes, this is their GitHub' })[0]!)
    expect(api.confirmGithub).toHaveBeenCalledWith('k1', 'roshm', false)
    expect(await screen.findByText('Reading GitHub')).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Roshini M' })).toBeTruthy()
    finish({ id: 'j1', status: 'done', steps: [], profile: verified })
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(verified))
  })

  test('other buttons disabled while confirming', async () => {
    api.confirmGithub.mockResolvedValue({ job_id: 'j1' })
    api.pollProfile.mockReturnValue(new Promise(() => {}))
    show()
    await userEvent.click(screen.getAllByRole('button', { name: 'Yes, this is their GitHub' })[0]!)
    for (const b of screen.getAllByRole('button', { name: /Yes, this is their GitHub|^No$/ }))
      expect((b as HTMLButtonElement).disabled).toBe(true)
  })

  test('conflict shows inline warning with link; confirm anyway resends force', async () => {
    api.confirmGithub.mockResolvedValueOnce({ conflict: 'https://linkedin.com/in/other' }).mockResolvedValueOnce({ job_id: 'j1' })
    api.pollProfile.mockReturnValue(new Promise(() => {}))
    show()
    await userEvent.click(screen.getAllByRole('button', { name: 'Yes, this is their GitHub' })[0]!)
    expect(await screen.findByText(/This GitHub links to a different LinkedIn:/)).toBeTruthy()
    expect(screen.getByRole('link', { name: /linkedin.com\/in\/other/ }).getAttribute('target')).toBe('_blank')
    await userEvent.click(screen.getByRole('button', { name: 'Confirm anyway' }))
    expect(api.confirmGithub).toHaveBeenLastCalledWith('k1', 'roshm', true)
  })

  test('failure shows copy and restores buttons', async () => {
    api.confirmGithub.mockResolvedValue({ job_id: 'j1' })
    api.pollProfile.mockResolvedValue({ id: 'j1', status: 'error', steps: [], error: "Couldn't read GitHub right now. Try again later." })
    const onChange = show()
    await userEvent.click(screen.getAllByRole('button', { name: 'Yes, this is their GitHub' })[0]!)
    expect(await screen.findByText("Couldn't read GitHub right now. Try again later.")).toBeTruthy()
    expect((screen.getAllByRole('button', { name: 'Yes, this is their GitHub' })[0] as HTMLButtonElement).disabled).toBe(false)
    expect(onChange).not.toHaveBeenCalled()
  })

  test('No hides the account; Show 1 hidden accounts brings it back', async () => {
    const hidden = { ...base, hidden_github: ['roshini2'] }
    api.setGithubHidden.mockResolvedValueOnce(hidden).mockResolvedValueOnce(base)
    const onChange = show()
    await userEvent.click(screen.getAllByRole('button', { name: 'No' })[1]!)
    expect(api.setGithubHidden).toHaveBeenCalledWith('k1', 'roshini2', true)
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(hidden))
  })

  test('hidden accounts are listed only behind the show link', async () => {
    api.setGithubHidden.mockResolvedValue(base)
    const onChange = show({ ...base, hidden_github: ['roshini2'] })
    expect(screen.queryByRole('link', { name: /roshini2/ })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Show 1 hidden accounts' }))
    expect(api.setGithubHidden).toHaveBeenCalledWith('k1', 'roshini2', false)
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(base))
  })

  test('Remove this GitHub shows only for verified and calls removeGithub', async () => {
    api.removeGithub.mockResolvedValue(base)
    const onChange = show(verified)
    expect(screen.getByText('Verified')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: 'Remove this GitHub' }))
    expect(api.removeGithub).toHaveBeenCalledWith('k1')
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(base))
  })

  test('no confirm buttons without a saved profile key', () => {
    render(<ProfileView profile={base} onNewSearch={() => {}} />)
    expect(screen.queryByRole('button', { name: 'Yes, this is their GitHub' })).toBeNull()
    expect(screen.getByRole('link', { name: /roshm/ })).toBeTruthy()
  })

  test('Remove not shown for GitHub the tool found itself', () => {
    show({ ...verified, github: { ...verified.github!, confirmed_by: 'self-linked' } })
    expect(screen.queryByRole('button', { name: 'Remove this GitHub' })).toBeNull()
  })
})
