import { documentClassText, sourceText, yearsText } from '../../format'
import type { CheckView } from '../../types'
import { YesNo } from './YesNo'

interface CheckDetailsProps {
  title: string
  check: CheckView
  requiredYears: number[]
  // Only the fast check's warnings reach the applicant (the thorough one runs later).
  applicantSawWarnings: boolean
}

/** What one automatic check found, in human words. */
export function CheckDetails({ title, check, requiredYears, applicantSawWarnings }: CheckDetailsProps) {
  // Compare against the years the slot needs today. Results are not re-run when a caseworker
  // changes the application date (decision 30), so the stored year_ok may be out of date.
  const yearMatches = check.tax_year === null ? null : requiredYears.includes(check.tax_year)
  const judgedDifferently = yearMatches !== null && check.year_ok !== null && check.year_ok !== yearMatches

  return (
    <section className="check">
      <h5 className="check-title">{title}</h5>
      <dl className="check-list">
        <div>
          <dt>Document type</dt>
          <dd>{documentClassText(check.document_class, check.looks_like)}</dd>
        </div>
        <div>
          <dt>Tax year</dt>
          <dd>
            {check.tax_year === null ? (
              <span className="muted">Not found</span>
            ) : (
              <>
                {check.tax_year}{' '}
                <YesNo value={yearMatches} yes="required year" no={`needs ${yearsText(requiredYears)}`} />
              </>
            )}
            {judgedDifferently && (
              <span className="muted small">
                {' '}
                (judged {check.year_ok ? 'correct' : 'wrong'} at upload, before the application date
                changed)
              </span>
            )}
          </dd>
        </div>
        <div>
          <dt>Complete</dt>
          <dd>
            <YesNo value={check.complete} />
          </dd>
        </div>
        <div>
          <dt>Readable</dt>
          <dd>
            <YesNo value={check.readable} />
          </dd>
        </div>
        {check.page_count > 0 && (
          <div>
            <dt>Pages</dt>
            <dd>
              {check.page_count} received
              {check.noa_pages.length > 0 && `; NOA pages: ${check.noa_pages.join(', ')}`}
            </dd>
          </div>
        )}
        <div>
          <dt>Issues</dt>
          <dd>
            {check.issues.length === 0 ? (
              <span className="muted">None</span>
            ) : (
              <ul className="issue-list">
                {check.issues.map((issue) => (
                  <li key={issue.code}>
                    {issue.label}
                    {issue.applicant_visible && applicantSawWarnings && (
                      <span className="tag">applicant saw this</span>
                    )}
                    {!issue.applicant_visible && <span className="tag tag-muted">caseworker only</span>}
                  </li>
                ))}
              </ul>
            )}
          </dd>
        </div>
        {check.model_self_report !== null && (
          <div>
            <dt>Model's own confidence (uncalibrated, not used for decisions)</dt>
            <dd>{check.model_self_report.toFixed(2)}</dd>
          </div>
        )}
        {check.error && (
          <div>
            <dt>Check error</dt>
            <dd className="error-text">{check.error}</dd>
          </div>
        )}
      </dl>
      <p className="muted small">
        {check.backend} · {sourceText(check.source)}
        {check.latency_ms !== null && ` · ${check.latency_ms} ms`}
      </p>
    </section>
  )
}
