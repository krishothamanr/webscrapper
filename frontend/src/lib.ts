import type { Candidate } from './types'

export const shouldAutoBuild = (cs: Candidate[]) => cs.length === 1 && cs[0].pinned

export const slug = (name: string) =>
  name
    .normalize('NFKD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
