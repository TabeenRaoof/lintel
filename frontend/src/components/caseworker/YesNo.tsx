/**
 * A tick or cross with a word, so the meaning doesn't rely on the symbol or its colour alone.
 * `null` means the check didn't look at this.
 */
export function YesNo({
  value,
  yes = 'Yes',
  no = 'No',
}: {
  value: boolean | null
  yes?: string
  no?: string
}) {
  if (value === null) {
    return <span className="muted">Not checked</span>
  }
  return value ? (
    <span className="mark mark-yes">
      <span aria-hidden="true">✓ </span>
      {yes}
    </span>
  ) : (
    <span className="mark mark-no">
      <span aria-hidden="true">✗ </span>
      {no}
    </span>
  )
}
