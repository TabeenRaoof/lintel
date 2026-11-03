/**
 * A small typed client for the Lintel backend.
 *
 * Every call goes to the same origin (/api/...), so the caseworker's session cookie is sent
 * automatically. Errors become an ApiError whose message is the server's `detail` text, ready to
 * show to the user.
 */

import type {
  Agency,
  ApplicantView,
  ApplicationDetail,
  BatchProposal,
  BatchResult,
  Caseworker,
  CreateApplicationRequest,
  CreateApplicationResponse,
  QueueRow,
  UploadResult,
} from './types'

/** An error from the server (or the network), with a message that is safe to show. */
export class ApiError extends Error {
  status: number // HTTP status code; 0 means the server couldn't be reached

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

interface RequestOptions {
  method?: 'GET' | 'POST'
  json?: unknown // sent as a JSON body
  form?: FormData // sent as multipart/form-data (file uploads)
  // Caseworker pages: a 401 means the session has ended, so send the user to the sign-in page.
  redirectOn401?: boolean
}

/** The sign-in page, remembering where to come back to afterwards. */
export function loginUrl(next?: string): string {
  const back = next ?? window.location.pathname + window.location.search
  return `/caseworker/login?next=${encodeURIComponent(back)}`
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', json, form, redirectOn401 = false } = options
  const headers: Record<string, string> = { Accept: 'application/json' }
  let body: BodyInit | undefined
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(json)
  } else if (form) {
    // Don't set Content-Type for FormData: the browser adds it with the multipart boundary.
    body = form
  }

  let response: Response
  try {
    response = await fetch(path, { method, headers, body, credentials: 'same-origin' })
  } catch {
    throw new ApiError(0, "We couldn't reach the server. Check your connection and try again.")
  }

  if (response.status === 401 && redirectOn401) {
    window.location.assign(loginUrl())
  }

  // Read the body once; it may be JSON, or empty, or (rarely) not JSON at all.
  const text = await response.text()
  let data: unknown = null
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = null
    }
  }

  if (!response.ok) {
    throw new ApiError(response.status, errorMessage(data, response.status))
  }
  return data as T
}

/**
 * FastAPI puts the reason in `detail`. It is a string for errors our code raises, and a list of
 * objects ({loc, msg, ...}) when request validation fails, so handle both.
 */
function errorMessage(data: unknown, status: number): string {
  const detail = (data as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string' && detail) {
    return detail
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) => {
        const entry = item as { msg?: string; loc?: unknown[] }
        const field = Array.isArray(entry.loc) ? entry.loc.slice(1).join(' › ') : ''
        return field ? `${field}: ${entry.msg ?? 'invalid'}` : (entry.msg ?? 'Invalid value')
      })
      .join('; ')
  }
  if (status >= 500) {
    return 'Something went wrong on our side. Please try again in a moment.'
  }
  return `The request failed (error ${status}).`
}

// ---------------------------------------------------------------------------
// Applicant
// ---------------------------------------------------------------------------

export function listAgencies(): Promise<Agency[]> {
  return request('/api/agencies')
}

export function createApplication(
  body: CreateApplicationRequest,
): Promise<CreateApplicationResponse> {
  return request('/api/applications', { method: 'POST', json: body })
}

export function getApplication(token: string): Promise<ApplicantView> {
  return request(`/api/apply/${encodeURIComponent(token)}`)
}

/** Upload 1 to 10 files (PDF, JPEG, PNG) for one slot; the server checks them in about a second. */
export function uploadToSlot(token: string, slotId: number, files: File[]): Promise<UploadResult> {
  const form = new FormData()
  for (const file of files) {
    form.append('files', file) // the backend expects the field name "files", repeated
  }
  return request(`/api/apply/${encodeURIComponent(token)}/slots/${slotId}/upload`, {
    method: 'POST',
    form,
  })
}

/** Batch upload: send every file; the server sorts the pages and proposes a slot for each. */
export function uploadBatch(token: string, files: File[]): Promise<BatchProposal> {
  const form = new FormData()
  for (const file of files) {
    form.append('files', file)
  }
  return request(`/api/apply/${encodeURIComponent(token)}/batch`, { method: 'POST', form })
}

/** Confirm where each document goes (slot_id null: don't use it). Each one is then checked. */
export function confirmBatch(
  token: string,
  batchId: number,
  assignments: { document: number; slot_id: number | null }[],
): Promise<{ results: BatchResult[] }> {
  return request(`/api/apply/${encodeURIComponent(token)}/batch/${batchId}/confirm`, {
    method: 'POST',
    json: { assignments },
  })
}

export function batchThumbnailUrl(token: string, batchId: number, pageIndex: number): string {
  return `/api/apply/${encodeURIComponent(token)}/batch/${batchId}/pages/${pageIndex}/thumbnail`
}

/** A slot's documents as one PDF, to download (made on request; decision 68). */
export function slotPdfUrl(token: string, slotId: number): string {
  return `/api/apply/${encodeURIComponent(token)}/slots/${slotId}/pdf`
}

// ---------------------------------------------------------------------------
// Caseworker
// ---------------------------------------------------------------------------

/** Sign in. A wrong username or password is a 401 with a message (no redirect here). */
export function login(username: string, password: string): Promise<Caseworker> {
  return request('/api/auth/login', { method: 'POST', json: { username, password } })
}

export function logout(): Promise<{ ok: boolean }> {
  return request('/api/auth/logout', { method: 'POST' })
}

/** The signed-in caseworker. Pass redirectOn401=false to just ask "am I signed in?". */
export function getMe(redirectOn401 = true): Promise<Caseworker> {
  return request('/api/auth/me', { redirectOn401 })
}

export function getQueue(): Promise<QueueRow[]> {
  return request('/api/caseworker/applications', { redirectOn401: true })
}

export function getApplicationDetail(id: number | string): Promise<ApplicationDetail> {
  return request(`/api/caseworker/applications/${id}`, { redirectOn401: true })
}

export function overrideDocument(
  documentId: number,
  decision: 'accept' | 'reject',
  note: string,
): Promise<{ ok: boolean }> {
  return request(`/api/caseworker/documents/${documentId}/override`, {
    method: 'POST',
    json: { decision, note },
    redirectOn401: true,
  })
}

export function changeApplicationDate(
  applicationId: number,
  applicationDate: string,
  note: string,
): Promise<{ application_date: string }> {
  return request(`/api/caseworker/applications/${applicationId}/application-date`, {
    method: 'POST',
    json: { application_date: applicationDate, note },
    redirectOn401: true,
  })
}

/** Link to one uploaded file (opened in a new tab; the session cookie authorizes it). */
export function fileUrl(documentId: number, fileId: number): string {
  return `/api/caseworker/documents/${documentId}/files/${fileId}`
}

/** A slot's documents as one PDF (NOA, then reassessment if both are on file), in a new tab. */
export function caseworkerSlotPdfUrl(slotId: number): string {
  return `/api/caseworker/slots/${slotId}/pdf`
}
