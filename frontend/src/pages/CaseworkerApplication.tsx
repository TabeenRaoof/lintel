import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError, caseworkerSlotPdfUrl, getApplicationDetail } from '../api'
import { Alert } from '../components/Alert'
import { Spinner } from '../components/Spinner'
import { AuditTable } from '../components/caseworker/AuditTable'
import { DateChangeForm } from '../components/caseworker/DateChangeForm'
import { DocumentCard } from '../components/caseworker/DocumentCard'
import { usePageTitle } from '../components/usePageTitle'
import { formatDate, formatDateTime, yearsText } from '../format'
import type { ApplicationDetail, CaseworkerMember, CaseworkerSlot } from '../types'

/** One application, for review: members, each slot's documents and checks, and the audit log. */
export function CaseworkerApplication() {
  const { id = '' } = useParams()
  const [detail, setDetail] = useState<ApplicationDetail | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [editingDate, setEditingDate] = useState(false)
  const [notice, setNotice] = useState('')
  usePageTitle(detail ? detail.contact_name : 'Application')

  const load = useCallback(() => {
    return getApplicationDetail(id)
      .then((data) => {
        setDetail(data)
        setError(null)
      })
      .catch((err: unknown) => {
        setError(err instanceof ApiError ? err : new ApiError(0, 'Something went wrong.'))
      })
  }, [id])

  useEffect(() => {
    load()
  }, [load])

  /** After a change: show a short confirmation and reload everything (including the audit log). */
  function changed(message: string) {
    setNotice(message)
    load()
  }

  if (error && !detail) {
    return (
      <div>
        <p>
          <Link to="/caseworker">← Back to applications</Link>
        </p>
        <Alert tone="danger" title={error.status === 404 ? 'Application not found' : "We couldn't load this application"}>
          <p>{error.status === 404 ? 'It may belong to another agency, or the link is wrong.' : error.message}</p>
        </Alert>
      </div>
    )
  }
  if (!detail) {
    return <Spinner label="Loading application…" />
  }

  return (
    <div className="application-detail">
      <p>
        <Link to="/caseworker">← Back to applications</Link>
      </p>
      <div className="page-title-row">
        <h1>{detail.contact_name}</h1>
        <button type="button" className="button button-secondary button-small" onClick={() => load()}>
          Refresh
        </button>
      </div>

      {notice && (
        <Alert tone="success">
          <p>{notice}</p>
        </Alert>
      )}
      {error && (
        <Alert tone="danger" title="We couldn't refresh this application">
          <p>{error.message}</p>
        </Alert>
      )}

      <section className="summary-panel" aria-label="Application summary">
        <dl className="summary-list">
          <div>
            <dt>Application date</dt>
            <dd>
              {formatDate(detail.application_date)}{' '}
              {!editingDate && (
                <button
                  type="button"
                  className="button button-link"
                  onClick={() => {
                    setNotice('')
                    setEditingDate(true)
                  }}
                >
                  Change<span className="visually-hidden"> application date</span>
                </button>
              )}
            </dd>
          </div>
          <div>
            <dt>Started</dt>
            <dd>{formatDateTime(detail.created_at)}</dd>
          </div>
          <div>
            <dt>Application</dt>
            <dd>#{detail.id}</dd>
          </div>
        </dl>
        {editingDate && (
          <DateChangeForm
            applicationId={detail.id}
            currentDate={detail.application_date}
            onCancel={() => setEditingDate(false)}
            onSaved={() => {
              setEditingDate(false)
              changed('Application date changed.')
            }}
          />
        )}
      </section>

      {detail.members.map((member) => (
        <MemberSection key={member.id} member={member} onChanged={changed} />
      ))}

      <section className="audit">
        <h2>Audit log</h2>
        <AuditTable entries={detail.audit} />
      </section>
    </div>
  )
}

function MemberSection({ member, onChanged }: { member: CaseworkerMember; onChanged: (message: string) => void }) {
  return (
    <section className="member-section" aria-labelledby={`member-${member.id}`}>
      <h2 id={`member-${member.id}`}>{member.full_name}</h2>
      <dl className="inline-list">
        <div>
          <dt>Date of birth</dt>
          <dd>{formatDate(member.date_of_birth)}</dd>
        </div>
        <div>
          <dt>Full-time student</dt>
          <dd>{member.full_time_student ? 'Yes' : 'No'}</dd>
        </div>
        <div>
          <dt>Needs NOA</dt>
          <dd>{member.needs_noa ? 'Yes' : 'No'}</dd>
        </div>
      </dl>

      {member.needs_noa && member.slots.length === 0 && (
        <p className="muted">
          No upload slots exist for this person (they didn't need NOAs on the original application
          date).
        </p>
      )}

      {member.slots.map((slot) => (
        <SlotSection key={slot.id} slot={slot} onChanged={onChanged} />
      ))}
    </section>
  )
}

function SlotSection({ slot, onChanged }: { slot: CaseworkerSlot; onChanged: (message: string) => void }) {
  return (
    <article className="slot-section">
      <h3>
        {slot.required ? (
          <>
            Slot {slot.slot} <span className="muted">· required tax year {yearsText(slot.years)}</span>
          </>
        ) : (
          <>
            {slot.label} <span className="muted">· optional, not checked automatically</span>
          </>
        )}
      </h3>

      {slot.reassessment_pair && (
        <p className="flag">NOA and reassessment for the same year: reassessment is current.</p>
      )}

      {slot.current && (
        <p>
          <a href={caseworkerSlotPdfUrl(slot.id)} target="_blank" rel="noopener noreferrer">
            Open all pages as one PDF
          </a>
          {slot.reassessment_pair && <span className="muted"> (the NOA, then the reassessment)</span>}
        </p>
      )}

      {slot.current ? (
        <DocumentCard
          title="Current document"
          document={slot.current}
          requiredYears={slot.years}
          checked={slot.required}
          allowOverride
          onChanged={() => onChanged('Decision saved.')}
        />
      ) : (
        <p className="muted">Nothing uploaded yet.</p>
      )}

      {slot.history.length > 0 && (
        <details className="history">
          <summary>Earlier uploads ({slot.history.length})</summary>
          {slot.history.map((document) => (
            <DocumentCard
              key={document.id}
              title={`Upload of ${formatDateTime(document.uploaded_at)}`}
              document={document}
              requiredYears={slot.years}
              checked={slot.required}
              allowOverride={false}
              onChanged={() => onChanged('Decision saved.')}
            />
          ))}
        </details>
      )}
    </article>
  )
}
