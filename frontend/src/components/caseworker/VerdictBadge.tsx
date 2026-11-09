import type { Verdict } from '../../types'

const VERDICTS: Record<Verdict, { label: string; tone: string }> = {
  passed: { label: 'Passed', tone: 'success' }, // automatic check found no problem
  flagged: { label: 'Flagged', tone: 'warning' }, // automatic check found a problem
  accepted: { label: 'Accepted', tone: 'info' }, // a caseworker accepted it
  rejected: { label: 'Rejected', tone: 'danger' }, // a caseworker rejected it
  pending: { label: 'Pending', tone: 'neutral' }, // no check result yet
  not_checked: { label: 'Not checked', tone: 'neutral' }, // an optional slot: never checked
}

export function VerdictBadge({ verdict }: { verdict: Verdict }) {
  const { label, tone } = VERDICTS[verdict] ?? { label: verdict, tone: 'neutral' }
  return <span className={`badge badge-${tone}`}>{label}</span>
}
