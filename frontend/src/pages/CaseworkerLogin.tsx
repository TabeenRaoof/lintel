import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { ApiError, getMe, login } from '../api'
import { Alert } from '../components/Alert'
import { usePageTitle } from '../components/usePageTitle'

/** Only follow `next` back into the caseworker area, never to another site. */
function safeNext(next: string | null): string {
  if (next && next.startsWith('/caseworker') && !next.startsWith('/caseworker/login')) {
    return next
  }
  return '/caseworker'
}

export function CaseworkerLogin() {
  usePageTitle('Caseworker sign in')
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const next = safeNext(searchParams.get('next'))

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  // Already signed in? Go straight to the queue (or wherever they were headed).
  useEffect(() => {
    getMe(false)
      .then(() => navigate(next, { replace: true }))
      .catch(() => {
        /* not signed in: stay on this page */
      })
  }, [navigate, next])

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setError('')
    if (!username.trim() || !password) {
      setError('Enter your username and password.')
      return
    }
    setSubmitting(true)
    try {
      await login(username.trim(), password)
      navigate(next, { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Something went wrong.')
      setSubmitting(false)
    }
  }

  return (
    <div className="narrow">
      <h1>Caseworker sign in</h1>
      <p className="lead">Sign in to review your agency's applications.</p>

      {error && (
        <Alert tone="danger" title="Sign-in failed">
          <p>{error}</p>
        </Alert>
      )}

      <form onSubmit={handleSubmit} noValidate className="login-form">
        <div className="field">
          <label htmlFor="username">Username</label>
          <input
            id="username"
            type="text"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            aria-invalid={Boolean(error) && !username.trim()}
          />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            aria-invalid={Boolean(error) && !password}
          />
        </div>
        <button type="submit" className="button button-primary" disabled={submitting}>
          {submitting ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
    </div>
  )
}
