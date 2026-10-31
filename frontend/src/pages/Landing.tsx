import { Link } from 'react-router-dom'
import { usePageTitle } from '../components/usePageTitle'

/** The front page: what Lintel is, and the two ways in. */
export function Landing() {
  usePageTitle('')
  return (
    <div className="landing">
      <h1>Lintel — housing application portal (demo)</h1>
      <p className="lead">
        Applying for social housing? Lintel lets you upload the tax documents your housing agency
        needs. Each Notice of Assessment is checked in about a second, so you can fix a problem
        right away instead of waiting weeks to hear back.
      </p>

      <h2>How it works</h2>
      <ol className="steps">
        <li>Start an application and list everyone who will live in the home.</li>
        <li>Save your private link. It's the only way back to your application.</li>
        <li>
          Upload a Notice of Assessment for each adult, for each tax year your agency asks for.
        </li>
      </ol>

      <div className="button-row">
        <Link to="/start" className="button button-primary button-large">
          Start an application
        </Link>
        <Link to="/caseworker/login" className="button button-secondary button-large">
          Caseworker sign in
        </Link>
      </div>
    </div>
  )
}
