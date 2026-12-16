import { describe, expect, test } from 'vitest'
import { shouldAutoBuild, slug } from './lib'
import type { Candidate } from './types'

const person = (pinned: boolean): Candidate => ({ id: 'c1', name: 'Ada', why: 'x', pinned })

describe('shouldAutoBuild', () => {
  test('one pinned candidate builds straight away', () => {
    expect(shouldAutoBuild([person(true)])).toBe(true)
  })

  test('one unpinned candidate still asks', () => {
    expect(shouldAutoBuild([person(false)])).toBe(false)
  })

  test('several or none still ask', () => {
    expect(shouldAutoBuild([person(true), person(false)])).toBe(false)
    expect(shouldAutoBuild([])).toBe(false)
  })
})

describe('slug', () => {
  test('strips accents', () => {
    expect(slug('José Núñez')).toBe('jose-nunez')
  })

  test('collapses symbols and trims dashes', () => {
    expect(slug('  A. Kumar (Dev) ')).toBe('a-kumar-dev')
  })
})
