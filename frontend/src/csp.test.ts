import { expect, test } from 'vitest'
import config from '../vercel.json'

const PHOTO_HOSTS = ['https://media.licdn.com', 'https://avatars.githubusercontent.com']

test('CSP lets profile photos load and be embedded in the PDF', () => {
  const csp: string = config.routes[0]?.headers?.['Content-Security-Policy'] ?? ''
  const directive = (name: string) => csp.split(';').map((d) => d.trim().split(/\s+/)).find(([n]) => n === name) ?? []
  for (const host of PHOTO_HOSTS) {
    expect(directive('img-src')).toContain(host)
    expect(directive('connect-src')).toContain(host)
  }
})
