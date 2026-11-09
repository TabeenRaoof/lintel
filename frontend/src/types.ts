/**
 * The shapes of the JSON the backend sends and receives.
 *
 * These mirror src/lintel/app/api_applicant.py and src/lintel/app/api_caseworker.py. If the
 * backend changes a field, change it here too and TypeScript will point at every place to update.
 *
 * Dates: "YYYY-MM-DD" strings are plain calendar dates (application date, date of birth).
 * Timestamps (uploaded_at, at, created_at) are ISO date-times in UTC.
 */

// ---------------------------------------------------------------------------
// Shared
// ---------------------------------------------------------------------------

export interface Agency {
  id: number
  name: string
  province: string
}

// ---------------------------------------------------------------------------
// Applicant (no login: the private link token is the key)
// ---------------------------------------------------------------------------

export interface MemberInput {
  full_name: string
  date_of_birth: string // YYYY-MM-DD
  full_time_student: boolean
}

/** Note: there is no application_date here on purpose. The server sets it (decision 29). */
export interface CreateApplicationRequest {
  agency_id: number
  contact_name: string
  members: MemberInput[]
}

export interface CreateApplicationResponse {
  token: string
  application_date: string
}

/** What the applicant sees about the document currently on file for a slot. */
export interface ApplicantDocument {
  uploaded_at: string
  files: number // how many files (pages or photos) were uploaded
  status: 'ok' | 'warning'
  messages: string[] // plain-language warnings, already written for the applicant
}

/** The fields every slot has, in both the applicant's and the caseworker's views. */
export interface SlotFields {
  id: number
  slot: string // "A" or "B" (NOAs), "P" or "I" (optional; decision 78)
  label: string // "Notice of Assessment", "Proof of Income Statement", "ID or status document"
  required: boolean // A and B: required and checked. P and I: optional, never checked
  years: number[] // preferred tax year first, then any other accepted years; [] if optional
}

export interface ApplicantSlot extends SlotFields {
  document: ApplicantDocument | null
}

export interface ApplicantMember {
  id: number
  full_name: string
  needs_noa: boolean
  slots: ApplicantSlot[]
}

export interface ApplicantView {
  agency: string
  contact_name: string
  application_date: string
  members: ApplicantMember[]
  batch_available: boolean // one adult needs NOAs, so "upload everything at once" is offered
}

export type UploadStatus = 'ok' | 'warning' | 'blocked'

export interface UploadResult {
  status: UploadStatus
  messages: string[]
  detected_year: number | null
  document_id: number
}

// ---------------------------------------------------------------------------
// Batch upload (decision 62): every file at once, sorted into documents by the server
// ---------------------------------------------------------------------------

export interface BatchPage {
  index: number // the page's number in the batch (for its thumbnail)
  file_name: string
  page_in_file: number
}

export type BatchReason =
  | 'matches'
  | 'not_noa' // we know what it is, and the application doesn't ask for it (a T4, a letter)
  | 'unmatched' // we can't tell what it is: maybe an ID, which nothing recognises
  | 'duplicate' // the same pages as another file in the batch
  | 'year_not_found'
  | 'years_differ' // its pages show different tax years
  | 'wrong_year'
  | 'unreadable'

export interface BatchDocument {
  index: number // sent back when confirming
  label: string // "Notice of Assessment, tax year 2024", "T4 slip"...
  note: string | null // why it has no slot, in plain language
  reason: BatchReason
  proposed_slot_id: number | null
  pages: BatchPage[]
}

export type BatchSlot = SlotFields

export interface BatchProposal {
  batch_id: number
  status: 'proposed' | 'confirmed'
  classifier: string
  slots: BatchSlot[]
  documents: BatchDocument[] // already sorted: slots A, B, P, I, other NOAs, everything else
}

/** One upload made at confirmation. Documents put in one optional slot go in as one upload. */
export interface BatchResult {
  index: number
  documents: number[] // the batch documents in this upload
  slot_id: number
  slot: string
  slot_name: string // "Slot A" or the optional slot's label
  status: UploadStatus
  messages: string[]
  document_id: number
}

// ---------------------------------------------------------------------------
// Caseworker (login with a session cookie)
// ---------------------------------------------------------------------------

export interface Caseworker {
  id: number
  username: string
  display_name: string
  agency: string
}

export interface QueueRow {
  id: number
  contact_name: string
  application_date: string
  slots_needed: number
  slots_uploaded: number
  flagged: number
  rejected: number
}

/**
 * passed / flagged come from the automatic check; accepted / rejected from a caseworker;
 * not_checked is a document in an optional slot nobody has decided on yet.
 */
export type Verdict = 'passed' | 'flagged' | 'accepted' | 'rejected' | 'pending' | 'not_checked'

export type DocumentClass = 'noa' | 'reassessment' | 'other_cra' | 'other' | 'unreadable'

export type CheckSource = 'text_layer' | 'ocr_rules' | 'vlm'

export interface CheckIssue {
  code: string
  label: string // short caseworker label, e.g. "Wrong tax year"
  applicant_visible: boolean // true if this kind of issue is shown to the applicant
}

/** One automatic check (fast or thorough) of a document. */
export interface CheckView {
  backend: string
  source: CheckSource | null
  document_class: DocumentClass | null
  looks_like: string | null
  tax_year: number | null
  year_ok: boolean | null
  complete: boolean | null
  readable: boolean | null
  noa_pages: number[]
  page_count: number
  issues: CheckIssue[]
  model_self_report: number | null // uncalibrated; shown for information only
  latency_ms: number | null
  error: string | null
}

/** Do the fast and thorough checks agree? Only meaningful when both have run. */
export interface Agreement {
  available: boolean
  agree?: boolean
  class_agrees?: boolean
  year_agrees?: boolean
}

export interface OverrideView {
  decision: 'accept' | 'reject'
  note: string
  by: string
  at: string
}

export interface DocumentFileView {
  id: number
  page_order: number
  content_type: string
}

export interface DocumentView {
  id: number
  status: string // "current", "replaced", "blocked" or "pending"
  uploaded_at: string
  verdict: Verdict
  files: DocumentFileView[]
  fast: CheckView | null
  thorough: CheckView | null
  agreement: Agreement
  overrides: OverrideView[]
}

export interface CaseworkerSlot extends SlotFields {
  current: DocumentView | null
  reassessment_pair: boolean
  history: DocumentView[] // earlier uploads, newest first
}

export interface CaseworkerMember {
  id: number
  full_name: string
  date_of_birth: string
  full_time_student: boolean
  needs_noa: boolean
  slots: CaseworkerSlot[]
}

export interface AuditEntry {
  at: string
  actor: string
  action: string
  target: string
  before: Record<string, unknown> | null
  after: Record<string, unknown> | null
}

export interface ApplicationDetail {
  id: number
  contact_name: string
  application_date: string
  created_at: string
  members: CaseworkerMember[]
  audit: AuditEntry[] // newest first
}
