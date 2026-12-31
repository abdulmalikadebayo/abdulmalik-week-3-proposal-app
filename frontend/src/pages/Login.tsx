import { useState } from 'react'
import { useAuth } from '../auth'
import { Notice } from '../components/Notice'

export function Login() {
  const { signIn } = useAuth()
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  async function submit(form: FormData) {
    setBusy(true)
    setError(null)
    try {
      await signIn(String(form.get('email')), String(form.get('password')))
    } catch (problem) {
      setError(problem)
      setBusy(false)
    }
  }

  return (
    <main className="login">
      <form
        onSubmit={(event) => {
          event.preventDefault()
          submit(new FormData(event.currentTarget))
        }}
      >
        <p className="brand">Koya Proposals</p>
        <h1>Sign in</h1>
        <p className="muted">Draft proposals, get them approved and send them to clients.</p>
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
          {busy ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
    </main>
  )
}
