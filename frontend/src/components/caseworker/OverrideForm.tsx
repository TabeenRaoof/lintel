import { useId, useState } from 'react'
import { ApiError, overrideDocument } from '../../api'
import { Alert } from '../Alert'

const MIN_NOTE = 5 // the backend requires a note of at least 5 characters

/** Accept or reject a document, overriding the automatic verdict. A note is required. */
export function OverrideForm({ documentId, onSaved }: { documentId: number; onSaved: () => void }) {
  const noteId = useId()
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function submit(decision: 'accept' | 'reject') {
    setError('')
    if (note.trim().length < MIN_NOTE) {
      setError(`Add a note explaining the decision (at least ${MIN_NOTE} characters).`)
      return
    }
    setSaving(true)
    try {
      await overrideDocument(documentId, decision, note.trim())
      setNote('')
      onSaved()
    } catch (err) {
      // The server checks the note too (422), so its message is shown if it disagrees.
      setError(err instanceof ApiError ? err.message : 'Something went wrong.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="override-form" onSubmit={(event) => event.preventDefault()} noValidate>
      <div className={`field ${error ? 'field-error' : ''}`}>
        <label htmlFor={noteId}>Decision note (required)</label>
        <p className="hint">Explain why you're accepting or rejecting this document. It's kept in the audit log.</p>
        {error && <p className="error-text" role="alert">{error}</p>}
        <textarea
          id={noteId}
          rows={3}
          maxLength={2000}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          aria-invalid={Boolean(error)}
        />
      </div>
      <div className="button-row">
        <button type="button" className="button button-accept" disabled={saving} onClick={() => submit('accept')}>
          Accept
        </button>
        <button type="button" className="button button-reject" disabled={saving} onClick={() => submit('reject')}>
          Reject
        </button>
      </div>
      {saving && <Alert tone="info"><p>Saving…</p></Alert>}
    </form>
  )
}
