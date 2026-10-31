import { describe, expect, it } from 'vitest'
import {
  applicantYearsText,
  documentClassText,
  formatDate,
  parseTimestamp,
  plural,
  yearsText,
} from './format'

describe('formatDate', () => {
  it('shows the calendar date as written, with no time-zone shift', () => {
    // new Date("2026-06-01") would be midnight UTC, which is May 31 in Canada.
    expect(formatDate('2026-06-01')).toBe('June 1, 2026')
  })

  it('returns anything that is not a date unchanged', () => {
    expect(formatDate('soon')).toBe('soon')
  })
})

describe('parseTimestamp', () => {
  it('reads a timestamp without a zone as UTC (SQLite drops it)', () => {
    expect(parseTimestamp('2026-10-31T08:15:00').toISOString()).toBe('2026-10-31T08:15:00.000Z')
  })

  it('keeps an explicit offset', () => {
    expect(parseTimestamp('2026-10-31T08:15:00-07:00').toISOString()).toBe(
      '2026-10-31T15:15:00.000Z',
    )
  })
})

describe('year wording', () => {
  it('names one year plainly', () => {
    expect(applicantYearsText([2024])).toBe('2024')
    expect(yearsText([2024])).toBe('2024')
  })

  it('explains the early-year window to applicants and abbreviates it for caseworkers', () => {
    expect(applicantYearsText([2025, 2023])).toBe(
      "2025 (or 2023 if your 2025 notice hasn't arrived yet)",
    )
    expect(yearsText([2025, 2023])).toBe('2025 (or 2023)')
  })
})

describe('documentClassText', () => {
  it('says what a non-NOA looks like', () => {
    expect(documentClassText('other_cra', 'T4 slip')).toBe('Other CRA document (T4 slip)')
    expect(documentClassText('noa', null)).toBe('Notice of Assessment')
    expect(documentClassText(null, null)).toBe('No answer from the check')
  })
})

describe('plural', () => {
  it('uses the singular only for one', () => {
    expect(plural(1, 'file')).toBe('1 file')
    expect(plural(3, 'file')).toBe('3 files')
  })
})
