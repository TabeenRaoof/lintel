import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError, getQueue } from '../api'
import { Alert } from '../components/Alert'
import { Spinner } from '../components/Spinner'
import { usePageTitle } from '../components/usePageTitle'
import { formatDate } from '../format'
import type { QueueRow } from '../types'
import { useCaseworker } from './CaseworkerLayout'

/** The caseworker's queue: their agency's applications, oldest application date first. */
export function CaseworkerQueue() {
  usePageTitle('Applications')
  const me = useCaseworker()
  const navigate = useNavigate()
  const [rows, setRows] = useState<QueueRow[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    getQueue()
      .then(setRows)
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : 'Something went wrong.'))
  }, [])

  return (
    <div>
      <h1>Applications</h1>
      <p className="muted">
        {me.agency}. Oldest application date first.
      </p>

      {error && (
        <Alert tone="danger" title="We couldn't load the queue">
          <p>{error}</p>
        </Alert>
      )}
      {!rows && !error && <Spinner label="Loading applications…" />}
      {rows && rows.length === 0 && <p>No applications yet.</p>}

      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table className="table table-clickable">
            <caption className="visually-hidden">Applications, oldest application date first</caption>
            <thead>
              <tr>
                <th scope="col">Contact name</th>
                <th scope="col">Application date</th>
                <th scope="col">Documents uploaded</th>
                <th scope="col">Flagged</th>
                <th scope="col">Rejected</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const href = `/caseworker/applications/${row.id}`
                return (
                  // The whole row is clickable for mouse users; the name is a real link for
                  // keyboard and screen-reader users.
                  <tr key={row.id} onClick={() => navigate(href)}>
                    <td>
                      <Link to={href} onClick={(event) => event.stopPropagation()}>
                        {row.contact_name}
                      </Link>
                    </td>
                    <td>{formatDate(row.application_date)}</td>
                    <td>
                      {row.slots_needed === 0
                        ? 'None needed'
                        : `${row.slots_uploaded} of ${row.slots_needed}`}
                    </td>
                    <td>
                      {row.flagged > 0 ? (
                        <span className="badge badge-warning">{row.flagged} flagged</span>
                      ) : (
                        <span className="muted">0</span>
                      )}
                    </td>
                    <td>
                      {row.rejected > 0 ? (
                        <span className="badge badge-danger">{row.rejected} rejected</span>
                      ) : (
                        <span className="muted">0</span>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
