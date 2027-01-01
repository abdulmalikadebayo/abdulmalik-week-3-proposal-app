import { BrowserRouter, Link, Outlet, Route, Routes } from 'react-router'
import { AuthProvider, useAuth } from './auth'
import { ClientProposal } from './pages/ClientProposal'
import { Login } from './pages/Login'
import { ProposalDetail } from './pages/ProposalDetail'
import { ProposalForm } from './pages/ProposalForm'
import { ProposalList } from './pages/ProposalList'

function StaffLayout() {
  const { profile, signOut } = useAuth()
  // The address is kept, so a manager's email link opens after signing in.
  if (!profile) return <Login />
  return (
    <div className={`staff ${profile.role}`}>
      <header className="topbar">
        <Link className="brand" to="/">
          Koya Proposals
        </Link>
        <span className="row">
          <span className="small who">{profile.user.email}</span>
          <span className="role-label">{profile.role === 'manager' ? 'Manager' : 'Sales'}</span>
          <button className="link" onClick={signOut}>
            Sign out
          </button>
        </span>
      </header>
      <Outlet />
    </div>
  )
}

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/p/:token" element={<ClientProposal />} />
        <Route
          element={
            <AuthProvider>
              <StaffLayout />
            </AuthProvider>
          }
        >
          <Route index element={<ProposalList />} />
          <Route path="/proposals/new" element={<ProposalForm />} />
          <Route path="/proposals/:id" element={<ProposalDetail />} />
          <Route path="/proposals/:id/edit" element={<ProposalForm />} />
          <Route
            path="*"
            element={
              <main className="page">
                <h1>Page not found</h1>
                <Link to="/">All proposals</Link>
              </main>
            }
          />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
