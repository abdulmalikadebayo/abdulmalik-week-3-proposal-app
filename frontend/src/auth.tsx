import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { getToken, onOtherTab, onSignedOut, request, setToken } from './api'
import { Notice } from './components/Notice'
import type { Profile, Role } from './types'

interface Auth {
  profile: Profile | null
  hasEnded: boolean
  signIn: (username: string, password: string, role: Role) => Promise<void>
  signOut: () => void
}

const AuthContext = createContext<Auth | null>(null)

export function useAuth() {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error('useAuth needs AuthProvider')
  return auth
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [profile, setProfile] = useState<Profile | null>(null)
  const [hasEnded, setHasEnded] = useState(false)
  const [loading, setLoading] = useState(Boolean(getToken()))
  const [error, setError] = useState<unknown>(null)

  useEffect(() => onOtherTab(() => location.reload()), [])
  useEffect(
    () =>
      onSignedOut(() => {
        setProfile(null)
        setHasEnded(true)
      }),
    [],
  )
  useEffect(() => {
    if (!getToken()) return
    request<Profile>('/user/profile/')
      .then(setProfile)
      // An expired token has already been cleared, so the sign-in page follows.
      .catch((problem) => getToken() && setError(problem))
      .finally(() => setLoading(false))
  }, [])

  async function signIn(username: string, password: string, role: Role) {
    const answer = await request<{ profile: Profile; token: string }>('/user/login/', {
      body: { username, password, role },
    })
    setToken(answer.token)
    setProfile(answer.profile)
    setHasEnded(false)
  }

  function signOut() {
    setToken(null)
    setProfile(null)
  }

  if (loading) return <p className="page muted">Loading…</p>
  if (error) {
    return (
      <main className="page narrow">
        <Notice error={error} />
        <button className="button" onClick={() => location.reload()}>
          Try again
        </button>
      </main>
    )
  }
  return <AuthContext value={{ profile, hasEnded, signIn, signOut }}>{children}</AuthContext>
}
