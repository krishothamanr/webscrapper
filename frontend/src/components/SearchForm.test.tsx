import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import { SearchForm } from './SearchForm'

const box = () => screen.getByRole('textbox', { name: /who are you looking for/i })

describe('SearchForm', () => {
  test('sends the typed description with Enter', async () => {
    const onSubmit = vi.fn()
    render(<SearchForm initial="" initialPdf={null} busy={false} onSubmit={onSubmit} />)
    await userEvent.type(box(), 'krishothaman studying in srm rmp, working at hcl guvi{Enter}')
    expect(onSubmit).toHaveBeenCalledWith('krishothaman studying in srm rmp, working at hcl guvi', null)
  })

  test('Shift+Enter adds a line instead of sending', async () => {
    const onSubmit = vi.fn()
    render(<SearchForm initial="" initialPdf={null} busy={false} onSubmit={onSubmit} />)
    await userEvent.type(box(), 'Ada{Shift>}{Enter}{/Shift}Lovelace')
    expect(onSubmit).not.toHaveBeenCalled()
    expect((box() as HTMLTextAreaElement).value).toBe('Ada\nLovelace')
  })

  test('send stays disabled until there is something to search', async () => {
    render(<SearchForm initial=" " initialPdf={null} busy={false} onSubmit={() => {}} />)
    expect((screen.getByRole('button', { name: /search/i }) as HTMLButtonElement).disabled).toBe(true)
  })

  test('keeps the previous text when refining', () => {
    render(<SearchForm initial="Ada in London" initialPdf={null} busy={false} onSubmit={() => {}} />)
    expect((box() as HTMLTextAreaElement).value).toBe('Ada in London')
  })

  test('attaches a LinkedIn PDF and sends it along', async () => {
    const onSubmit = vi.fn()
    render(<SearchForm initial="Ada Lovelace" initialPdf={null} busy={false} onSubmit={onSubmit} />)
    const pdf = new File(['%PDF'], 'ada.pdf', { type: 'application/pdf' })
    await userEvent.upload(screen.getByLabelText(/attach resume or linkedin pdf/i), pdf)
    expect(screen.getByText('ada.pdf')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /search/i }))
    expect(onSubmit).toHaveBeenCalledWith('Ada Lovelace', pdf)
  })

  test('a PDF alone is enough to send, and says it skips the search', async () => {
    const onSubmit = vi.fn()
    render(<SearchForm initial="" initialPdf={null} busy={false} onSubmit={onSubmit} />)
    const pdf = new File(['%PDF'], 'cv.pdf', { type: 'application/pdf' })
    await userEvent.upload(screen.getByLabelText(/attach resume or linkedin pdf/i), pdf)
    expect(screen.getByText(/no search needed/i)).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /search/i }))
    expect(onSubmit).toHaveBeenCalledWith('', pdf)
  })

  test('says typed text is ignored when a PDF is attached', () => {
    const pdf = new File(['%PDF'], 'cv.pdf', { type: 'application/pdf' })
    render(<SearchForm initial="Ada" initialPdf={pdf} busy={false} onSubmit={() => {}} />)
    expect(screen.getByText('Using the PDF, so the typed text is ignored.')).toBeTruthy()
  })

  test('warns about a PDF over 5 MB and does not submit', async () => {
    const onSubmit = vi.fn()
    render(<SearchForm initial="Ada Lovelace" initialPdf={null} busy={false} onSubmit={onSubmit} />)
    const big = new File([new Uint8Array(6 * 1024 * 1024)], 'cv.pdf', { type: 'application/pdf' })
    await userEvent.upload(screen.getByLabelText(/attach resume or linkedin pdf/i), big)
    expect(screen.getByText('PDF must be 5 MB or smaller')).toBeTruthy()
    await userEvent.type(box(), '{Enter}')
    expect(onSubmit).not.toHaveBeenCalled()
  })
  test('search hint copy', () => {
    render(<SearchForm initial="" initialPdf={null} busy={false} onSubmit={() => {}} />)
    expect(
      screen.getByText(
        'Start with a name, email or profile link. Add college, company or city if you know them. Or attach their resume or LinkedIn PDF (profile → More → Save to PDF) to skip the search.',
      ),
    ).toBeTruthy()
  })
})
