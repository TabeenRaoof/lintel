import { useId, useState, type FormEvent } from 'react'
import { ApiError, changeApplicationDate } from '../../api'

const MIN_NOTE = 5 // the backend requires a note of at least 5 characters

interface DateChangeFormProps {
  applicationId: number
  currentDate: string
  onSaved: () => void
  onCancel: () => void
}

/** Change the application date. Only caseworkers can, with a required note (decisions 29, 30). */
export function DateChangeForm({ applicationId, currentDate, onSaved, onCancel }: DateChangeFormProps) {
  const dateId = useId()
  const noteId = useId()
  const [date, setDate] = useState(currentDate)
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setError('')
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) {
      setError('Enter a valid date.')
      return
    }
    if (note.trim().length < MIN_NOTE) {
      setError(`Add a note explaining the change (at least ${MIN_NOTE} characters).`)
      return
    }
    setSaving(true)
    try {
      await changeApplicationDate(applicationId, date, note.trim())
      onSaved()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Something went wrong.')
      setSaving(false)
    }
  }

  return (
    <form className="inline-form" onSubmit={handleSubmit} noValidate>
      {error && <p className="error-text" role="alert">{error}</p>}
      <div className="field">
        <label htmlFor={dateId}>New application date</label>
        <input
          id={dateId}
          type="date"
          className="input-date"
          value={date}
          onChange={(event) => setDate(event.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor={noteId}>Reason for the change (required)</label>
        <p className="hint">
          For example, "Paper application received March 1". Existing check results are not re-run.
        </p>
        <textarea id={noteId} rows={2} maxLength={2000} value={note} onChange={(event) => setNote(event.target.value)} />
      </div>
      <div className="button-row">
        <button type="submit" className="button button-primary" disabled={saving}>
          {saving ? 'Saving…' : 'Save date'}
        </button>
        <button type="button" className="button button-secondary" onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </div>
    </form>
  )
}
