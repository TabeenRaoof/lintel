import { fileUrl } from '../../api'
import { contentTypeText, formatDateTime, plural } from '../../format'
import type { Agreement, DocumentView } from '../../types'
import { CheckDetails } from './CheckDetails'
import { OverrideForm } from './OverrideForm'
import { VerdictBadge } from './VerdictBadge'

const STATUS_TEXT: Record<string, string> = {
  current: 'Current',
  replaced: 'Replaced by a later upload',
  blocked: 'Blocked at upload (not accepted)',
  pending: 'Pending',
}

interface DocumentCardProps {
  title: string
  document: DocumentView
  requiredYears: number[]
  checked: boolean // false in an optional slot: no automatic checks to show (decision 78)
  allowOverride: boolean // only the current document gets the Accept / Reject form
  onChanged: () => void
}

/** One uploaded document: verdict, what each check found, files, and caseworker decisions. */
export function DocumentCard({ title, document, requiredYears, checked, allowOverride, onChanged }: DocumentCardProps) {
  return (
    <div className="document-card">
      <div className="document-card-header">
        <h4>{title}</h4>
        <VerdictBadge verdict={document.verdict} />
      </div>
      <p className="muted small">
        Uploaded {formatDateTime(document.uploaded_at)} · {plural(document.files.length, 'file')} ·{' '}
        {STATUS_TEXT[document.status] ?? document.status} · document #{document.id}
      </p>

      {!checked ? (
        <p className="muted">Not checked automatically: an optional document. Open the files to review it.</p>
      ) : document.fast ? (
        <CheckDetails
          title="Automatic check (fast)"
          check={document.fast}
          requiredYears={requiredYears}
          applicantSawWarnings
        />
      ) : (
        <p className="muted">Automatic check: no result yet.</p>
      )}

      {!checked ? null : document.thorough ? (
        <>
          <CheckDetails
            title="Second check (thorough)"
            check={document.thorough}
            requiredYears={requiredYears}
            applicantSawWarnings={false}
          />
          <AgreementLine agreement={document.agreement} />
        </>
      ) : (
        <p className="muted">Second check: not run.</p>
      )}

      <div className="files">
        <h5>Files</h5>
        <ul className="file-links">
          {document.files.map((file) => (
            <li key={file.id}>
              <a href={fileUrl(document.id, file.id)} target="_blank" rel="noopener noreferrer">
                View file {file.page_order} ({contentTypeText(file.content_type)})
                <span className="visually-hidden"> (opens in a new tab)</span>
              </a>
            </li>
          ))}
        </ul>
      </div>

      {document.overrides.length > 0 && (
        <div className="overrides">
          <h5>Caseworker decisions</h5>
          <ul className="override-list">
            {document.overrides.map((override, index) => (
              <li key={`${override.at}-${index}`}>
                <span className={`badge badge-${override.decision === 'accept' ? 'info' : 'danger'}`}>
                  {override.decision === 'accept' ? 'Accepted' : 'Rejected'}
                </span>{' '}
                by {override.by}, {formatDateTime(override.at)}
                <blockquote className="override-note">{override.note}</blockquote>
              </li>
            ))}
          </ul>
        </div>
      )}

      {allowOverride && <OverrideForm documentId={document.id} onSaved={onChanged} />}
    </div>
  )
}

/** "Agreement": do the fast and thorough checks give the same type and year? */
function AgreementLine({ agreement }: { agreement: Agreement }) {
  if (!agreement.available) {
    return <p className="muted">Agreement: second check not available.</p>
  }
  if (agreement.agree) {
    return (
      <p className="agreement agreement-yes">
        <strong>Agreement:</strong> Fast and thorough checks agree.
      </p>
    )
  }
  const parts: string[] = []
  if (agreement.class_agrees === false) parts.push('document type')
  if (agreement.year_agrees === false) parts.push('year')
  return (
    <p className="agreement agreement-no">
      <strong>Agreement:</strong> Fast and thorough checks disagree on {parts.join(' and ') || 'the result'}.
    </p>
  )
}
