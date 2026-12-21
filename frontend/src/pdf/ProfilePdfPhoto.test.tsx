// @vitest-environment node
// pdfkit can't embed images under jsdom (its Uint8Array is from another realm), so this runs in plain Node.
import { pdf } from '@react-pdf/renderer'
import { expect, test } from 'vitest'
import type { Profile } from '../types'
import { ProfilePdf } from './ProfilePdf'

// 1x1 white PNG
const PNG = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8/5+hHgAHggJ/PchI7wAAAABJRU5ErkJggg=='
const profile: Profile = {
  name: 'Roshini M',
  headline: null,
  location: null,
  email: null,
  phone: null,
  summary: null,
  analysis: null,
  linkedin_url: null,
  github_url: null,
  portfolio_url: null,
  experience: [],
  education: [],
  skills: [],
  github: null,
  possible_github: [],
  projects: [],
  other_links: [],
  sources: [],
  notes: [],
}

test('embeds the photo in the PDF when one is given', async () => {
  const text = async (photo?: string) =>
    new TextDecoder('latin1').decode(await (await pdf(<ProfilePdf profile={profile} photo={photo} />).toBlob()).arrayBuffer())
  expect(await text()).not.toContain('/Subtype /Image')
  expect(await text(PNG)).toContain('/Subtype /Image')
})
