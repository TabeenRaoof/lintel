import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { ApiError, getApplication } from '../api'
import { Alert } from '../components/Alert'
import { CopyLink } from '../components/CopyLink'
import { Spinner } from '../components/Spinner'
import { BatchUpload } from '../components/applicant/BatchUpload'
import { SlotCard } from '../components/applicant/SlotCard'
import { usePageTitle } from '../components/usePageTitle'
import { formatDate } from '../format'
import type { ApplicantView } from '../types'

/**
 * The applicant's page, reached through their private link (/apply/<token>).
 * There is no login: whoever has the link can see and add to this application.
 */
export function ApplicantDashboard() {
  usePageTitle('Your application')
  const { token = '' } = useParams()
  const location = useLocation()
  const justCreated = Boolean((location.state as { justCreated?: boolean } | null)?.justCreated)

  const [view, setView] = useState<ApplicantView | null>(null)
  const [error, setError] = useState<ApiError | null>(null)

  const load = useCallback(() => {
    getApplication(token)
      .then((data) => {
        setView(data)
        setError(null)
      })
      .catch((err: unknown) => {
        setError(err instanceof ApiError ? err : new ApiError(0, 'Something went wrong.'))
      })
  }, [token])

  useEffect(load, [load])

  const privateUrl = `${window.location.origin}/apply/${token}`

  if (error && !view) {
    return (
      <div className="narrow">
        <h1>We couldn't open this application</h1>
        {error.status === 404 ? (
          <Alert tone="danger" title="This link isn't valid">
            <p>
              Check that you copied the whole link. If you've lost it, contact your housing agency,
              or <Link to="/start">start a new application</Link>.
            </p>
          </Alert>
        ) : (
          <Alert tone="danger">
            <p>{error.message}</p>
          </Alert>
        )}
      </div>
    )
  }

  if (!view) {
    return <Spinner label="Loading your application…" />
  }

  // Progress across the household's required slots (the NOAs); the optional ones don't count.
  const slots = view.members.flatMap((member) => member.slots).filter((slot) => slot.required)
  const uploaded = slots.filter((slot) => slot.document !== null).length

  return (
    <div>
      <h1>Your application</h1>

      {justCreated ? (
        <div className="save-link-panel" role="region" aria-labelledby="save-link-heading">
          <h2 id="save-link-heading">Save this private link now</h2>
          <p>
            <strong>This link is the only way back to your application.</strong> There's no account
            or password. Bookmark it, or copy it somewhere safe, before you leave this page. Keep it
            private: anyone with the link can see and add to your application.
          </p>
          <CopyLink url={privateUrl} label="Your private link" />
        </div>
      ) : (
        <details className="link-details">
          <summary>Your private link</summary>
          <p className="hint">Keep it private: anyone with the link can see and add to this application.</p>
          <CopyLink url={privateUrl} label="Private link" />
        </details>
      )}

      <section className="summary-panel" aria-label="Application summary">
        <dl className="summary-list">
          <div>
            <dt>Housing agency</dt>
            <dd>{view.agency}</dd>
          </div>
          <div>
            <dt>Contact</dt>
            <dd>{view.contact_name}</dd>
          </div>
          <div>
            <dt>Application date</dt>
            <dd>
              {formatDate(view.application_date)}
              <p className="hint">
                This is your place in line. It's kept even if you replace documents later.
              </p>
            </dd>
          </div>
          {slots.length > 0 && (
            <div>
              <dt>Required documents</dt>
              <dd>
                {uploaded} of {slots.length} uploaded
              </dd>
            </div>
          )}
        </dl>
      </section>

      {error && (
        <Alert tone="danger" title="We couldn't refresh this page">
          <p>{error.message}</p>
        </Alert>
      )}

      {view.batch_available && <BatchUpload token={token} onConfirmed={load} />}

      <h2>Household members</h2>
      {slots.length > 0 && (
        <p>
          Each adult below needs a Notice of Assessment (or Notice of Reassessment) for each tax year
          shown. Upload every page. A Proof of Income Statement and an ID or status document are
          optional: add them if you have them.
        </p>
      )}

      {view.members.map((member) => (
        <section className="member-section" key={member.id} aria-labelledby={`member-${member.id}`}>
          <h3 className="member-name" id={`member-${member.id}`}>
            {member.full_name}
          </h3>
          {member.needs_noa ? (
            <div className="slot-grid">
              {member.slots.map((slot) => (
                <SlotCard key={slot.id} token={token} slot={slot} onUploaded={load} />
              ))}
            </div>
          ) : (
            <p className="muted">No NOA needed: under 18 or a full-time student.</p>
          )}
        </section>
      ))}
    </div>
  )
}
