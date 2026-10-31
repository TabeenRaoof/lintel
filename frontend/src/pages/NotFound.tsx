import { Link } from 'react-router-dom'
import { usePageTitle } from '../components/usePageTitle'

export function NotFound() {
  usePageTitle('Page not found')
  return (
    <div>
      <h1>Page not found</h1>
      <p>
        We couldn't find that page. If you typed the address, check it for mistakes, or{' '}
        <Link to="/">go to the front page</Link>.
      </p>
    </div>
  )
}
