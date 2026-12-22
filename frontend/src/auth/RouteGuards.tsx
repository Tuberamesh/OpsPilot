import type { ReactNode } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import type { UserRole } from '../api/types'
import { LoadingState } from '../components/Feedback'
import { useAuth } from './useAuth'

export function RequireUser({ children }: { children: ReactNode }) {
  const { user, loading, error, retry } = useAuth()
  const location = useLocation()
  if (loading) return <LoadingState label="Checking your session" />
  if (error) {
    return (
      <section className="panel auth-message" role="alert">
        <h1>Session check failed</h1>
        <p>{error}</p>
        <button className="button button--secondary" type="button" onClick={() => void retry()}>
          Try again
        </button>
      </section>
    )
  }
  if (!user) {
    return <Navigate to="/login" replace state={{ from: location }} />
  }
  return children
}

export function RequireRole({
  roles,
  children,
}: {
  roles: UserRole[]
  children: ReactNode
}) {
  const { user } = useAuth()
  if (!user) return <Navigate to="/login" replace />
  if (!roles.includes(user.role)) {
    return (
      <section className="panel auth-message" role="status">
        <h1>Access denied</h1>
        <p>Your account does not have permission to open this page.</p>
        <Link className="button button--secondary" to="/">Return to overview</Link>
      </section>
    )
  }
  return children
}
