/**
 * The Lintel wordmark: a simple doorway (a beam resting on two posts) next to the name.
 * A lintel is the beam over a doorway.
 */
export function Logo() {
  return (
    <span className="logo">
      <svg className="logo-mark" viewBox="0 0 32 32" aria-hidden="true" focusable="false">
        <rect x="4" y="5" width="24" height="5" rx="1" />
        <rect x="7" y="10" width="4" height="18" />
        <rect x="21" y="10" width="4" height="18" />
      </svg>
      <span className="logo-text">Lintel</span>
    </span>
  )
}
