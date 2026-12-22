import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import axios from 'axios'
import {
  fetchCurrentUser,
  login as loginRequest,
  logout as logoutRequest,
  register as registerRequest,
} from '../api/auth'
import { getApiErrorMessage } from '../api/errors'
import type { User } from '../api/types'
import { AuthContext } from './AuthContext'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    try {
      setUser(await fetchCurrentUser())
      setError(null)
    } catch (requestError: unknown) {
      setUser(null)
      if (axios.isAxiosError(requestError) && requestError.response?.status === 401) {
        setError(null)
      } else {
        setError(getApiErrorMessage(requestError, 'Could not verify your session.'))
      }
    } finally {
      setLoading(false)
    }
  }, [])

  const retry = useCallback(async () => {
    setLoading(true)
    await refresh()
  }, [refresh])

  useEffect(() => {
    // Resolve the server session before protected routes decide where to navigate.
    // oxlint-disable-next-line react/set-state-in-effect
    void refresh()
    const expire = () => {
      setUser(null)
      setError(null)
    }
    window.addEventListener('opspilot:session-expired', expire)
    return () => window.removeEventListener('opspilot:session-expired', expire)
  }, [refresh])

  const login = useCallback(async (email: string, password: string) => {
    setUser(await loginRequest({ email, password }))
    setError(null)
  }, [])

  const register = useCallback(async (email: string, password: string) => {
    setUser(await registerRequest({ email, password }))
    setError(null)
  }, [])

  const logout = useCallback(async () => {
    await logoutRequest()
    setUser(null)
  }, [])

  const value = useMemo(
    () => ({ user, loading, error, retry, login, register, logout }),
    [user, loading, error, retry, login, register, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
