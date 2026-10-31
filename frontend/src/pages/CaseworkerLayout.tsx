import { useEffect, useState } from 'react'
import { Outlet, useNavigate, useOutletContext } from 'react-router-dom'
import { ApiError, getMe, logout } from '../api'
import { Alert } from '../components/Alert'
import { Spinner } from '../components/Spinner'
import type { Caseworker } from '../types'

/**
 * Wraps every signed-in caseworker page (/caseworker and below).
 *
 * It checks the session once (GET /api/auth/me). With no session the API client sends the
 * browser to the sign-in page. The signed-in caseworker is shared with the pages inside through
 * the router's outlet context (see useCaseworker below).
 */
export function CaseworkerLayout() {
  const navigate = useNavigate()
  const [me, setMe] = useState<Caseworker | null>(null)
  const [error, setError] = useState('')
  const [signingOut, setSigningOut] = useState(false)

  useEffect(() => {
    getMe()
      .then(setMe)
      .catch((err: unknown) => {
        // A 401 is already redirecting to the sign-in page; show anything else.
        if (!(err instanceof ApiError && err.status === 401)) {
          setError(err instanceof ApiError ? err.message : 'Something went wrong.')
        }
      })
  }, [])

  async function handleSignOut() {
    setSigningOut(true)
    try {
      await logout()
    } finally {
      navigate('/caseworker/login', { replace: true })
    }
  }

  if (error) {
    return (
      <Alert tone="danger" title="We couldn't check your sign-in">
        <p>{error}</p>
      </Alert>
    )
  }
  if (!me) {
    return <Spinner label="Checking your sign-in…" />
  }

  return (
    <div className="caseworker">
      <div className="caseworker-bar">
        <p className="caseworker-who">
          Signed in as <strong>{me.display_name}</strong>
          <span className="caseworker-agency"> · {me.agency}</span>
        </p>
        <button
          type="button"
          className="button button-secondary button-small"
          onClick={handleSignOut}
          disabled={signingOut}
        >
          Sign out
        </button>
      </div>
      <Outlet context={me} />
    </div>
  )
}

/** The signed-in caseworker, for pages rendered inside CaseworkerLayout. */
export function useCaseworker(): Caseworker {
  return useOutletContext<Caseworker>()
}
