import { Link, Outlet } from 'react-router-dom'
import { Logo } from './Logo'

/** The frame around every page: skip link, header with the logo, main content, footer. */
export function SiteLayout() {
  return (
    <div className="site">
      <a className="skip-link" href="#main">
        Skip to main content
      </a>
      <header className="site-header">
        <div className="container site-header-inner">
          <Link to="/" className="site-home" aria-label="Lintel home">
            <Logo />
          </Link>
          <span className="demo-tag">Demo</span>
        </div>
      </header>
      <main id="main" className="container site-main" tabIndex={-1}>
        <Outlet />
      </main>
      <footer className="site-footer">
        <div className="container">Demo with synthetic documents only.</div>
      </footer>
    </div>
  )
}
