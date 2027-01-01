import { useState } from 'react'
import { useAuth } from '../auth'
import { Notice } from '../components/Notice'
import type { Role } from '../types'

const ROLES: { value: Role; label: string; does: string }[] = [
  { value: 'sales', label: 'Sales', does: 'Write proposals and send them to clients.' },
  { value: 'manager', label: 'Manager', does: 'Review proposals and approve them.' },
]
const ROLE_KEY = 'koya-role'

export function Login() {
  const { signIn, hasEnded } = useAuth()
  const [role, setRole] = useState<Role>(
    localStorage.getItem(ROLE_KEY) === 'manager' ? 'manager' : 'sales',
  )
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  async function submit(form: FormData) {
    setBusy(true)
    setError(null)
    try {
      await signIn(String(form.get('email')), String(form.get('password')), role)
      localStorage.setItem(ROLE_KEY, role)
    } catch (problem) {
      setError(problem)
      setBusy(false)
    }
  }

  return (
    <main className={`login ${role}`}>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          submit(new FormData(event.currentTarget))
        }}
      >
        <p className="brand">Koya Proposals</p>
        <h1>Sign in</h1>
        <fieldset className="roles">
          <legend>Who is signing in?</legend>
          {ROLES.map(({ value, label, does }) => (
            <label key={value} className="role">
              <input
                type="radio"
                name="role"
                value={value}
                checked={role === value}
                onChange={() => {
                  setRole(value)
                  setError(null)
                }}
              />
              <span>
                <strong>{label}</strong>
                <span className="muted small block">{does}</span>
              </span>
            </label>
          ))}
        </fieldset>
        {hasEnded && !error && (
          <Notice tone="warning">
            <p>Your session has ended. Sign in again.</p>
          </Notice>
        )}
        {error != null && <Notice error={error} />}
        <label htmlFor="email">Email</label>
        <input id="email" name="email" type="email" autoComplete="username" required autoFocus />
        <label htmlFor="password">Password</label>
        <input
          id="password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
        />
        <button className="button primary" disabled={busy}>
          {busy ? 'Signing in…' : `Sign in as ${role === 'manager' ? 'Manager' : 'Sales'}`}
        </button>
      </form>
    </main>
  )
}
