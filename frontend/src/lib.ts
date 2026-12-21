import type { Candidate } from './types'

export const shouldAutoBuild = (cs: Candidate[]) => cs.length === 1 && cs[0].pinned

export const slug = (name: string) =>
  name
    .normalize('NFKD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')

export const shortDate = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })

export const photoProxyUrl = (url: string) => `/api/photo?url=${encodeURIComponent(url)}`

