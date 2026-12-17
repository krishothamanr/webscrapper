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

  test('none of these returns to the form', async () => {
    const onRefine = vi.fn()
    render(<CandidateList candidates={[ada]} onPick={() => {}} onRefine={onRefine} />)
    await userEvent.click(screen.getByRole('button', { name: 'None of these, refine' }))
    expect(onRefine).toHaveBeenCalledOnce()
  })

  test('GitHub is the first link shown on a card', () => {
    render(<CandidateList candidates={[{ ...ada, github_url: 'https://github.com/ada' }]} onPick={() => {}} onRefine={() => {}} />)
    const card = screen.getByRole('button', { name: /lovelace/i })
    expect(card.textContent).toMatch(/GitHub.*LinkedIn/)
  })

  test('card shows role, education, about and GitHub status', () => {
    const rich = { ...ada, role: 'SEO Analyst', company: 'HCL GUVI', education: 'BTech CSE, SRM', about: 'I grow organic traffic.' }
    render(<CandidateList candidates={[rich, jose]} onPick={() => {}} onRefine={() => {}} />)
    const card = screen.getByRole('button', { name: /lovelace/i })
    expect(card.textContent).toContain('SEO Analyst at HCL GUVI · London')
    expect(card.textContent).toContain('BTech CSE, SRM')
    expect(card.textContent).toContain('I grow organic traffic.')
    expect(card.textContent).toContain('No GitHub yet')
  })

  test('card with a GitHub link says so', () => {
    render(<CandidateList candidates={[{ ...ada, linkedin_github: 'https://github.com/ada' }]} onPick={() => {}} onRefine={() => {}} />)
    expect(screen.getByRole('button', { name: /lovelace/i }).textContent).toContain('GitHub link found')
  })
})
