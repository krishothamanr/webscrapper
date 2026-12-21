import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, test } from 'vitest'
import { Avatar } from './Avatar'

describe('Avatar', () => {
  test('shows the photo when there is one', () => {
    render(<Avatar name="Roshini M" url="https://media.licdn.com/p.jpg" />)
    expect(screen.getByRole('img', { name: 'Photo of Roshini M' }).getAttribute('src')).toBe(
      '/api/photo?url=https%3A%2F%2Fmedia.licdn.com%2Fp.jpg',
    )
  })

  test('shows initials without a photo', () => {
    const { container } = render(<Avatar name="Rithika Sri P" />)
    expect(container.textContent).toBe('RS')
  })

  test('falls back to initials when the photo fails to load', () => {
    const { container } = render(<Avatar name="Roshini M" url="https://media.licdn.com/gone.jpg" />)
    fireEvent.error(screen.getByRole('img'))
    expect(screen.queryByRole('img')).toBeNull()
    expect(container.textContent).toBe('RM')
  })
})
