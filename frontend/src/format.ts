/**
 * Small helpers that turn API values into words for the screen.
 */

import type { CheckSource, DocumentClass } from './types'

const LOCALE = 'en-CA'

/**
 * A plain calendar date ("2026-10-31") as "October 31, 2026".
 *
 * Built from its parts instead of `new Date("2026-10-31")`, which JavaScript reads as midnight
 * UTC and would show as October 30 in Canada.
 */
export function formatDate(isoDate: string): string {
  const [year, month, day] = isoDate.split('-').map(Number)
  if (!year || !month || !day) {
    return isoDate
  }
  return new Date(year, month - 1, day).toLocaleDateString(LOCALE, {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  })
}

/**
 * Read a server timestamp. The server stores times in UTC; with SQLite the timezone suffix is
 * dropped ("2026-10-31T08:15:00"), so a timestamp without one is treated as UTC.
 */
export function parseTimestamp(iso: string): Date {
  const hasZone = /([zZ]|[+-]\d{2}:?\d{2})$/.test(iso)
  return new Date(hasZone ? iso : `${iso}Z`)
}

/** A server timestamp in the viewer's local time, e.g. "Oct. 31, 2026, 2:15 a.m.". */
export function formatDateTime(iso: string): string {
  const date = parseTimestamp(iso)
  if (Number.isNaN(date.getTime())) {
    return iso
  }
  return date.toLocaleString(LOCALE, { dateStyle: 'medium', timeStyle: 'short' })
}

/** Today's date as "YYYY-MM-DD" in local time (for the max of a date-of-birth input). */
export function todayIso(): string {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

/** "1 file" / "3 files". */
export function plural(count: number, word: string, pluralWord = `${word}s`): string {
  return `${count} ${count === 1 ? word : pluralWord}`
}

/**
 * The tax year(s) a slot needs, in applicant language:
 *   [2024]       -> "2024"
 *   [2025, 2023] -> "2025 (or 2023 if your 2025 notice hasn't arrived yet)"
 */
export function applicantYearsText(years: number[]): string {
  if (years.length === 0) {
    return 'the required year'
  }
  const [preferred, ...others] = years
  if (others.length === 0) {
    return String(preferred)
  }
  return `${preferred} (or ${others.join(' or ')} if your ${preferred} notice hasn't arrived yet)`
}

/** The tax year(s) a slot needs, short form for caseworkers: "2025 (or 2023)". */
export function yearsText(years: number[]): string {
  if (years.length === 0) {
    return 'unknown'
  }
  const [preferred, ...others] = years
  return others.length ? `${preferred} (or ${others.join(', ')})` : String(preferred)
}

/** The kind of document a check found, in plain words. */
export function documentClassText(
  documentClass: DocumentClass | null,
  looksLike: string | null,
): string {
  switch (documentClass) {
    case 'noa':
      return 'Notice of Assessment'
    case 'reassessment':
      return 'Notice of Reassessment'
    case 'other_cra':
      return looksLike ? `Other CRA document (${looksLike})` : 'Other CRA document'
    case 'other':
      return looksLike ? `Not a tax document (${looksLike})` : 'Not a tax document'
    case 'unreadable':
      return 'Unreadable'
    default:
      return 'No answer from the check'
  }
}

/** How a check reached its answer. */
export function sourceText(source: CheckSource | null): string {
  switch (source) {
    case 'text_layer':
      return 'PDF text layer'
    case 'ocr_rules':
      return 'OCR and rules'
    case 'vlm':
      return 'vision model'
    default:
      return 'no source'
  }
}

/** "application/pdf" -> "PDF", "image/jpeg" -> "JPEG image". */
export function contentTypeText(contentType: string): string {
  if (contentType === 'application/pdf') return 'PDF'
  if (contentType === 'image/jpeg') return 'JPEG image'
  if (contentType === 'image/png') return 'PNG image'
  return contentType
}

/** A compact one-line JSON for the audit log, or a dash for nothing. */
export function compactJson(value: unknown): string {
  if (value === null || value === undefined) {
    return '—'
  }
  return JSON.stringify(value)
}
