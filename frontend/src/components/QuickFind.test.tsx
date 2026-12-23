import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Profile } from '../types'
import { HistoryList } from './HistoryList'
import { PinnedList } from './PinnedList'
import { ProfileView } from './ProfileView'

vi.mock('../api', () => ({
  listHistory: () =>
    Promise.resolve([
      { id: 's1', label: 'Roshini M, Salem', created_at: '2026-12-20T00:00:00Z', profiles: [{ key: 'k1', name: 'Roshini M' }] },
      { id: 's2', label: 'sridevi@gmail.com', created_at: '2026-12-21T00:00:00Z', profiles: [{ key: 'k2', name: 'Sridevimanju R' }] },
    ]),
  listPins: () =>
    Promise.resolve([
      { id: 'p1', key: 'k1', name: 'Roshini M', note: 'call Friday', created_at: '2026-12-20T00:00:00Z' },
      { id: 'p2', key: 'k2', name: 'Sridevimanju R', note: '', created_at: '2026-12-21T00:00:00Z' },
    ]),
  deleteSearch: vi.fn(),
  saveNote: vi.fn(),
  unpin: vi.fn(),
}))
vi.mock('../pdf/ProfilePdf', () => ({ downloadProfilePdf: vi.fn() }))

test('history search box filters by search text and profile name', async () => {
  render(<HistoryList onOpen={() => {}} onError={() => {}} />)
  await screen.findByText('Roshini M, Salem')
  await userEvent.type(screen.getByRole('searchbox', { name: 'Search history' }), 'sridevi')
  expect(screen.queryByText('Roshini M, Salem')).toBeNull()
  expect(screen.getByText('sridevi@gmail.com')).toBeTruthy()
  await userEvent.clear(screen.getByRole('searchbox'))
  await userEvent.type(screen.getByRole('searchbox'), 'zzz')
  expect(screen.getByText('No searches match “zzz”.')).toBeTruthy()
})

test('pinned search box filters by name and note', async () => {
  render(<PinnedList onOpen={() => {}} onError={() => {}} />)
  await screen.findByText('Sridevimanju R')
  await userEvent.type(screen.getByRole('searchbox', { name: 'Search pinned profiles' }), 'friday')
  expect(screen.getByText('Roshini M')).toBeTruthy()
  expect(screen.queryByText('Sridevimanju R')).toBeNull()
})

test('Copy summary puts the profile as text on the clipboard', async () => {
  const user = userEvent.setup()
  const writeText = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue()
  const p = {
    name: 'Ada Lovelace', headline: { value: 'Engineer', source_url: 'x' }, location: { value: 'London', source_url: 'x' }, email: null, phone: null,
    summary: 'Writes compilers.', analysis: null, linkedin_url: 'https://linkedin.com/in/ada', github_url: 'https://github.com/ada', portfolio_url: null,
    experience: [], education: [], skills: [], github: null, possible_github: [], projects: [], other_links: [], sources: [], notes: [],
  } as Profile
  render(<ProfileView profile={p} onNewSearch={() => {}} />)
  await user.click(screen.getByRole('button', { name: 'Copy summary' }))
  const text = writeText.mock.calls[0]![0]
  for (const bit of ['Ada Lovelace', 'Engineer', 'London', 'LinkedIn: https://linkedin.com/in/ada', 'GitHub: https://github.com/ada', 'Writes compilers.'])
    expect(text).toContain(bit)
  expect(await screen.findByRole('button', { name: 'Copied' })).toBeTruthy()
})
