import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import { SearchForm } from './SearchForm'

describe('SearchForm', () => {
  test('sends the name and leaves blank details out', async () => {
    const onSubmit = vi.fn()
    render(<SearchForm initial={{ name: '' }} initialPdf={null} busy={false} onSubmit={onSubmit} />)
    await userEvent.type(screen.getByLabelText('Name'), 'Ada Lovelace')
    await userEvent.click(screen.getByRole('button', { name: /find matches/i }))
    expect(onSubmit).toHaveBeenCalledWith({ name: 'Ada Lovelace' }, null)
  })

  test('keeps refined values and opens details when any are set', () => {
    render(<SearchForm initial={{ name: 'Ada', city: 'London' }} initialPdf={null} busy={false} onSubmit={() => {}} />)
    expect((screen.getByLabelText('City') as HTMLInputElement).value).toBe('London')
  })

  test('warns about a PDF over 5 MB and does not submit', async () => {
    const onSubmit = vi.fn()
    render(<SearchForm initial={{ name: 'Ada Lovelace' }} initialPdf={null} busy={false} onSubmit={onSubmit} />)
    await userEvent.click(screen.getByRole('button', { name: /add details/i }))
    const big = new File([new Uint8Array(6 * 1024 * 1024)], 'cv.pdf', { type: 'application/pdf' })
    await userEvent.upload(screen.getByLabelText(/linkedin pdf/i), big)
    expect(screen.getByText('PDF must be 5 MB or smaller')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /find matches/i }))
    expect(onSubmit).not.toHaveBeenCalled()
  })
})
