import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, authApi, refreshSession, subscribeSession } from '../lib/api'
import type { Me, Permission } from '../lib/types'
import { errorMessage } from '../lib/utils'

type Status = 'loading' | 'ready' | 'error'

/** Why the user was sent back to the login screen (shown there as a note). */
export type AuthNotice = 'sessionExpired' | 'passwordChanged'

type AuthValue = {
  status: Status
  bootError: string | null
  setupDone: boolean
  user: Me | null
  notice: AuthNotice | null
  /** Whether the signed-in user holds a permission (server-provided list). */
  can: (permission: Permission) => boolean
  login: (email: string, password: string) => Promise<void>
  setup: (name: string, email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  changePassword: (currentPassword: string, newPassword: string) => Promise<void>
  retryBoot: () => void
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>('loading')
  const [bootError, setBootError] = useState<string | null>(null)
  const [setupDone, setSetupDone] = useState(true)
  const [user, setUser] = useState<Me | null>(null)
  const [notice, setNotice] = useState<AuthNotice | null>(null)
  const [bootKey, setBootKey] = useState(0)
  const userRef = useRef<Me | null>(null)
  /** Set while we end the session on purpose, so it is not reported as "expired". */
  const leaving = useRef(false)

  // Keep React state in sync with the in-memory session (login, refresh, expiry).
  useEffect(
    () =>
      subscribeSession((next) => {
        if (!next && userRef.current && !leaving.current) setNotice('sessionExpired')
        if (next) setNotice(null)
        userRef.current = next
        setUser(next)
      }),
    [],
  )

  useEffect(() => {
    let cancelled = false
    async function boot() {
      setStatus('loading')
      try {
        const { setup_done } = await api.get<{ setup_done: boolean }>('/api/setup')
        if (cancelled) return
        setSetupDone(setup_done)
        if (setup_done && !userRef.current) {
          // Restore the session from the httpOnly refresh cookie (401 → show the login page).
          const result = await refreshSession()
          if (cancelled) return
          if (result === 'error') throw new Error('Could not restore the session.')
        }
        setBootError(null)
        setStatus('ready')
      } catch (err) {
        if (cancelled) return
        setBootError(errorMessage(err))
        setStatus('error')
      }
    }
    void boot()
    return () => {
      cancelled = true
    }
  }, [bootKey])

  const login = useCallback(async (email: string, password: string) => {
    await authApi.login(email, password)
  }, [])

  const setup = useCallback(async (name: string, email: string, password: string) => {
    await authApi.setup(name, email, password)
    setSetupDone(true)
  }, [])

  const endSession = useCallback((reason: AuthNotice | null) => {
    userRef.current = null
    setUser(null)
    setNotice(reason)
  }, [])

  const logout = useCallback(async () => {
    leaving.current = true
    try {
      await authApi.logout()
    } finally {
      leaving.current = false
      endSession(null)
    }
  }, [endSession])

  const changePassword = useCallback(
    async (currentPassword: string, newPassword: string) => {
      await authApi.changePassword(currentPassword, newPassword)
      // The server revoked every session, this one included.
      endSession('passwordChanged')
    },
    [endSession],
  )

  const can = useCallback((permission: Permission) => user?.permissions.includes(permission) ?? false, [user])

  const retryBoot = useCallback(() => setBootKey((k) => k + 1), [])

  const value = useMemo<AuthValue>(
    () => ({
      status,
      bootError,
      setupDone,
      user,
      notice,
      can,
      login,
      setup,
      logout,
      changePassword,
      retryBoot,
    }),
    [status, bootError, setupDone, user, notice, can, login, setup, logout, changePassword, retryBoot],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
