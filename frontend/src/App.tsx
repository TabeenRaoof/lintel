import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { SiteLayout } from './components/SiteLayout'
import { ApplicantDashboard } from './pages/ApplicantDashboard'
import { CaseworkerApplication } from './pages/CaseworkerApplication'
import { CaseworkerLayout } from './pages/CaseworkerLayout'
import { CaseworkerLogin } from './pages/CaseworkerLogin'
import { CaseworkerQueue } from './pages/CaseworkerQueue'
import { Landing } from './pages/Landing'
import { NotFound } from './pages/NotFound'
import { StartApplication } from './pages/StartApplication'

/**
 * Every page of the app. FastAPI sends index.html for any non-API path, so these URLs also work
 * when opened directly or refreshed.
 */
export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<SiteLayout />}>
          {/* Applicants: no login, the private link is the key. */}
          <Route path="/" element={<Landing />} />
          <Route path="/start" element={<StartApplication />} />
          <Route path="/apply/:token" element={<ApplicantDashboard />} />

          {/* Caseworkers: sign in, then everything under /caseworker checks the session. */}
          <Route path="/caseworker/login" element={<CaseworkerLogin />} />
          <Route path="/caseworker" element={<CaseworkerLayout />}>
            <Route index element={<CaseworkerQueue />} />
            <Route path="applications/:id" element={<CaseworkerApplication />} />
          </Route>

          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
