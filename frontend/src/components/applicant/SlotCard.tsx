import { useId, useRef, useState, type ChangeEvent } from 'react'
import { ApiError, uploadToSlot } from '../../api'
import { applicantYearsText, formatDateTime, plural } from '../../format'
import type { ApplicantSlot, UploadResult } from '../../types'
import { Alert } from '../Alert'
import { Spinner } from '../Spinner'

// The same limits the backend enforces (src/lintel/app/storage.py and config.py). Checking here
// too gives a quicker, clearer message; the server still has the final say.
const MAX_FILES = 10
const MAX_BYTES = 15 * 1024 * 1024
const ALLOWED_TYPES = ['application/pdf', 'image/jpeg', 'image/png']
const ALLOWED_EXTENSIONS = ['.pdf', '.jpg', '.jpeg', '.png']
const ACCEPT = [...ALLOWED_EXTENSIONS, ...ALLOWED_TYPES].join(',')

function isAllowed(file: File): boolean {
  const name = file.name.toLowerCase()
  return ALLOWED_TYPES.includes(file.type) || ALLOWED_EXTENSIONS.some((ext) => name.endsWith(ext))
}

function sizeText(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

interface SlotCardProps {
  token: string
  slot: ApplicantSlot
  onUploaded: () => void // ask the dashboard to reload, so the status below is up to date
}

/**
 * One document "slot" for one adult: which tax year it needs, what's on file, and the upload.
 *
 * Applicants only ever see plain-language messages from the server here: no check details,
 * issue codes or confidence numbers (those are for caseworkers).
 */
export function SlotCard({ token, slot, onUploaded }: SlotCardProps) {
  const inputId = useId()
  const hintId = useId()
  const inputRef = useRef<HTMLInputElement>(null)

  const [selected, setSelected] = useState<File[]>([])
  const [fileError, setFileError] = useState('')
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState('')
  const [result, setResult] = useState<UploadResult | null>(null)

  const onFile = slot.document
  const preferredYear = slot.years[0]

  /** Files picked in the file chooser are added to the list (so photos can be added in turns). */
  function handleFilesChosen(event: ChangeEvent<HTMLInputElement>) {
    const chosen = Array.from(event.target.files ?? [])
    event.target.value = '' // allow choosing the same file again after removing it
    if (chosen.length === 0) return

    setResult(null)
    setUploadError('')
    const rejected = chosen.filter((file) => !isAllowed(file))
    const tooBig = chosen.filter((file) => isAllowed(file) && file.size > MAX_BYTES)
    const good = chosen.filter((file) => isAllowed(file) && file.size <= MAX_BYTES)

    const problems: string[] = []
    if (rejected.length) {
      problems.push(`${rejected.map((f) => f.name).join(', ')}: only PDF, JPG and PNG files can be uploaded.`)
    }
    if (tooBig.length) {
      problems.push(`${tooBig.map((f) => f.name).join(', ')}: each file must be under 15 MB.`)
    }

    setSelected((current) => {
      // Skip files already in the list (same name, size and date).
      const same = (a: File, b: File) =>
        a.name === b.name && a.size === b.size && a.lastModified === b.lastModified
      const merged = [...current, ...good.filter((file) => !current.some((c) => same(c, file)))]
      if (merged.length > MAX_FILES) {
        problems.push(`You can upload at most ${MAX_FILES} files at once.`)
        return merged.slice(0, MAX_FILES)
      }
      return merged
    })
    setFileError(problems.join(' '))
  }

  function removeFile(index: number) {
    setSelected((current) => current.filter((_, i) => i !== index))
    setFileError('')
  }

  /** "Upload a different file": clear the last result and open the file chooser again. */
  function chooseAgain() {
    setResult(null)
    setSelected([])
    setFileError('')
    inputRef.current?.click()
  }

  async function handleUpload() {
    if (selected.length === 0) {
      setFileError('Choose at least one file first.')
      return
    }
    setUploading(true)
    setUploadError('')
    setResult(null)
    try {
      const outcome = await uploadToSlot(token, slot.id, selected)
      setResult(outcome)
      setSelected([])
      onUploaded()
    } catch (error) {
      // A 422 means the server refused the files (wrong type, too big...). Its message says why.
      setUploadError(error instanceof ApiError ? error.message : 'The upload failed. Please try again.')
      // Refused files would fail again, so clear them. After a network or server error (status 0
      // or 5xx) keep them, so trying again is one click.
      if (error instanceof ApiError && error.status >= 400 && error.status < 500) {
        setSelected([])
      }
    } finally {
      setUploading(false)
    }
  }

  // While a fresh ok/warning result is showing, it already describes what's on file.
  const showCurrentStatus = !result || result.status === 'blocked'

  return (
    <article className="slot-card">
      <header className="slot-card-header">
        <h4>Notice of Assessment for tax year {applicantYearsText(slot.years)}</h4>
        <StatusBadge status={onFile?.status ?? null} />
      </header>

      {/* --- The result of the upload that just finished --- */}
      {result?.status === 'ok' && (
        <Alert tone="success" title={result.detected_year ? `Looks good — tax year ${result.detected_year} found` : 'Looks good'}>
          <p>Your document has been saved. You don't need to do anything else for this one.</p>
        </Alert>
      )}

      {result?.status === 'warning' && (
        <Alert tone="warning" title="Please check this document">
          <ul className="message-list">
            {result.messages.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
          <p>
            We've saved it and noted this for your caseworker. If you have the right document, upload
            it instead.
          </p>
          <div className="button-row">
            <button type="button" className="button button-primary" onClick={chooseAgain}>
              Upload a different file
            </button>
            <button type="button" className="button button-secondary" onClick={() => setResult(null)}>
              Keep this one anyway
            </button>
          </div>
        </Alert>
      )}

      {result?.status === 'blocked' && (
        <Alert tone="danger" title="This document wasn't accepted">
          <ul className="message-list">
            {result.messages.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
          <div className="button-row">
            <button type="button" className="button button-primary" onClick={chooseAgain}>
              Upload a different file
            </button>
          </div>
        </Alert>
      )}

      {uploadError && (
        <Alert tone="danger" title="We couldn't upload your files">
          <p>{uploadError}</p>
        </Alert>
      )}

      {/* --- What's on file now (from the server) --- */}
      {showCurrentStatus && (
        <div className="slot-current">
          {onFile === null ? (
            <p className="muted">Nothing uploaded yet.</p>
          ) : (
            <>
              <p>
                {result?.status === 'blocked' ? 'Still on file: ' : 'On file: '}
                uploaded {formatDateTime(onFile.uploaded_at)} ({plural(onFile.files, 'file')}).
              </p>
              {onFile.status === 'warning' && onFile.messages.length > 0 && (
                <div className="slot-current-warnings">
                  <p>Saved with a note for your caseworker:</p>
                  <ul className="message-list">
                    {onFile.messages.map((message) => (
                      <li key={message}>{message}</li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* --- Upload control --- */}
      {uploading ? (
        <Spinner label="Checking your document…" />
      ) : (
        <div className="upload">
          {/* The real file input is visually hidden but still focusable; the label looks like a
              button. Keyboard users tab to the input and press Space or Enter to open it. */}
          <input
            ref={inputRef}
            id={inputId}
            className="file-input"
            type="file"
            multiple
            accept={ACCEPT}
            onChange={handleFilesChosen}
            aria-describedby={hintId}
          />
          <label htmlFor={inputId} className="button button-secondary file-label">
            {selected.length ? 'Add more files' : onFile ? 'Choose files to replace it' : 'Choose files'}
          </label>
          <p className="hint" id={hintId}>
            PDF, JPG or PNG, up to {MAX_FILES} files, each under 15 MB. Phone photos: one photo per
            page, all pages.
            {slot.years.length > 1 && ` If you have your ${preferredYear} notice, upload that one.`}
          </p>

          {fileError && <p className="error-text" role="alert">{fileError}</p>}

          {selected.length > 0 && (
            <>
              <ul className="file-list" aria-label="Files to upload">
                {selected.map((file, index) => (
                  <li key={`${file.name}-${file.size}-${file.lastModified}`}>
                    <span className="file-name">{file.name}</span>
                    <span className="muted"> {sizeText(file.size)}</span>
                    <button type="button" className="button button-link" onClick={() => removeFile(index)}>
                      Remove<span className="visually-hidden"> {file.name}</span>
                    </button>
                  </li>
                ))}
              </ul>
              <button type="button" className="button button-primary" onClick={handleUpload}>
                Upload and check {plural(selected.length, 'file')}
              </button>
            </>
          )}
        </div>
      )}
    </article>
  )
}

function StatusBadge({ status }: { status: 'ok' | 'warning' | null }) {
  if (status === 'ok') return <span className="badge badge-success">Received</span>
  if (status === 'warning') return <span className="badge badge-warning">Needs attention</span>
  return <span className="badge badge-neutral">Not uploaded</span>
}
