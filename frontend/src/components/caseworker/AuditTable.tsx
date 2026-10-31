import { compactJson, formatDateTime } from '../../format'
import type { AuditEntry } from '../../types'

/** Everything that happened to this application, newest first. */
export function AuditTable({ entries }: { entries: AuditEntry[] }) {
  if (entries.length === 0) {
    return <p className="muted">No audit entries.</p>
  }
  return (
    <div className="table-wrap">
      <table className="table table-audit">
        <caption className="visually-hidden">Audit log, newest first</caption>
        <thead>
          <tr>
            <th scope="col">Time</th>
            <th scope="col">Actor</th>
            <th scope="col">Action</th>
            <th scope="col">Target</th>
            <th scope="col">Before → after</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry, index) => (
            <tr key={`${entry.at}-${index}`}>
              <td className="nowrap">{formatDateTime(entry.at)}</td>
              <td>{entry.actor}</td>
              <td>{entry.action}</td>
              <td className="nowrap">{entry.target}</td>
              <td>
                <code className="json">{compactJson(entry.before)}</code>
                <span aria-hidden="true"> → </span>
                <span className="visually-hidden"> changed to </span>
                <code className="json">{compactJson(entry.after)}</code>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
