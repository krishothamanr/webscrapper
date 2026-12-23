import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import type { Candidate } from '../types'
import { CandidateList } from './CandidateList'

const ada: Candidate = {
  id: 'c1',
  name: 'Ada Lovelace',
  headline: 'Analyst at Babbage & Co',
  location: 'London',
  linkedin_url: 'https://linkedin.com/in/ada',
  why: 'Name and company match',
  pinned: false,
}
const jose: Candidate = { id: 'c2', name: 'José Núñez', location: 'Chennai', why: 'Name and city match', pinned: false }

describe('CandidateList', () => {
  test('empty list explains and offers a refine', async () => {
    const onRefine = vi.fn()
    render(<CandidateList candidates={[]} onPick={() => {}} onRefine={onRefine} />)
    expect(screen.getByText('No one found. Add a company, college, city or a link.')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /refine/i }))
    expect(onRefine).toHaveBeenCalledOnce()
  })

  test('renders a card per candidate and picks the clicked one', async () => {
    const onPick = vi.fn()
    render(<CandidateList candidates={[ada, jose]} onPick={onPick} onRefine={() => {}} />)
    expect(screen.getAllByRole('button', { name: /lovelace|núñez/i })).toHaveLength(2)
    await userEvent.click(screen.getByRole('button', { name: /núñez/i }))
    expect(onPick).toHaveBeenCalledWith(jose)
  })

  test('filter narrows the list, ignoring accents', async () => {
    render(<CandidateList candidates={[ada, jose]} onPick={() => {}} onRefine={() => {}} />)
    await userEvent.type(screen.getByRole('searchbox'), 'nunez')
    expect(screen.queryByRole('button', { name: /lovelace/i })).toBeNull()
    expect(screen.getByRole('button', { name: /núñez/i })).toBeTruthy()
  })

  test('filter with no hits says so', async () => {
    render(<CandidateList candidates={[ada, jose]} onPick={() => {}} onRefine={() => {}} />)
    await userEvent.type(screen.getByRole('searchbox'), 'zzz')
    expect(screen.getByText(/no match for/i)).toBeTruthy()
  })

  test('Back returns to the form', async () => {
    const onRefine = vi.fn()
    render(<CandidateList candidates={[ada]} onPick={() => {}} onRefine={onRefine} />)
    await userEvent.click(screen.getByRole('button', { name: 'Back' }))
    expect(onRefine).toHaveBeenCalledOnce()
  })

  test('shows where they studied and filters by college', async () => {
    const roshini: Candidate = {
      ...jose,
      id: 'c3',
      name: 'Roshini M',
      education: [{ school: 'Government College of Engineering, Salem', degree: 'BE', start: '2019', end: '2023', source_url: 'https://linkedin.com/in/r' }],
      experience: [{ title: 'Big Data Engineer', company: 'Saturam', start: 'Aug 2023', end: 'Present', description: null, source_url: 'https://linkedin.com/in/r' }],
    }
    render(<CandidateList candidates={[ada, roshini]} onPick={() => {}} onRefine={() => {}} />)
    expect(screen.getByText('Studied at Government College of Engineering, Salem')).toBeTruthy()
    expect(screen.getByText('Big Data Engineer at Saturam · Chennai')).toBeTruthy()
    await userEvent.type(screen.getByRole('searchbox'), 'salem')
    expect(screen.queryByRole('button', { name: /lovelace/i })).toBeNull()
    expect(screen.getByRole('button', { name: /roshini/i })).toBeTruthy()
  })

  test('GitHub is the first link shown on a card', () => {
    render(<CandidateList candidates={[{ ...ada, github_url: 'https://github.com/ada' }]} onPick={() => {}} onRefine={() => {}} />)
    const card = screen.getByRole('button', { name: /lovelace/i })
    expect(card.textContent).toMatch(/GitHub.*LinkedIn/)
  })

  test('card without a GitHub link says so', () => {
    render(<CandidateList candidates={[ada]} onPick={() => {}} onRefine={() => {}} />)
    expect(screen.getByRole('button', { name: /lovelace/i }).textContent).toContain('No GitHub yet')
  })

  test('card with a GitHub link says so', () => {
    render(<CandidateList candidates={[{ ...ada, linkedin_github: 'https://github.com/ada' }]} onPick={() => {}} onRefine={() => {}} />)
    expect(screen.getByRole('button', { name: /lovelace/i }).textContent).toContain('GitHub link found')
  })
  test('shows From your link and Same email tags', () => {
    const linked: Candidate = { ...jose, id: 'l1', name: 'Sridevi K', from_link: true }
    const mail: Candidate = { ...jose, id: 'e1', name: 'Sridevi P', email_match: true }
    render(<CandidateList candidates={[linked, mail]} onPick={() => {}} onRefine={() => {}} />)
    expect(screen.getByText('From your link')).toBeTruthy()
    expect(screen.getByText('Same email')).toBeTruthy()
  })

  test('divider appears only when tagged and untagged cards both exist', () => {
    const linked: Candidate = { ...jose, id: 'l1', name: 'Sridevi K', from_link: true }
    const other: Candidate = { ...jose, id: 'c9', name: 'Sridevi M' }
    const { unmount } = render(<CandidateList candidates={[linked, other]} onPick={() => {}} onRefine={() => {}} />)
    expect(screen.getByText('Other people named Sridevi M')).toBeTruthy()
    unmount()
    render(<CandidateList candidates={[ada, jose]} onPick={() => {}} onRefine={() => {}} />)
    expect(screen.queryByText(/Other people named/)).toBeNull()
  })
})
