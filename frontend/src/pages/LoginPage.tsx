import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { getApiErrorMessage } from '../api/errors'
import { useAuth } from '../auth/useAuth'

export function LoginPage() {
  const { user, loading, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  if (!loading && user) return <Navigate to="/" replace />

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await login(email, password)
      const requestedPath = (
        location.state as { from?: { pathname?: string } } | null
      )?.from?.pathname
      const safePath = requestedPath?.startsWith('/')
        && !requestedPath.startsWith('//')
        && requestedPath !== '/login'
        ? requestedPath
        : '/'
      navigate(safePath, { replace: true })
    } catch (loginError: unknown) {
      setError(getApiErrorMessage(loginError, 'Could not sign in.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-card">
        <Link className="brand auth-brand" to="/" aria-label="OpsPilot">
          <span className="brand__mark" aria-hidden="true">O</span>
          <span className="brand__name">OpsPilot</span>
        </Link>
        <h1>Sign in</h1>
        <p>Access your incident workspace.</p>
        <form className="form-panel auth-form" aria-label="Sign in" onSubmit={handleSubmit}>
          {error && <div className="form-error" role="alert">{error}</div>}
          <div className="form-field">
            <label htmlFor="login-email">Email</label>
            <input
              id="login-email"
              type="email"
              autoComplete="username"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              maxLength={254}
              required
            />
          </div>
          <div className="form-field">
            <label htmlFor="login-password">Password</label>
            <input
              id="login-password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              maxLength={256}
              required
            />
          </div>
          <button className="button button--primary" type="submit" disabled={submitting}>
            {submitting ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
        <p className="auth-switch">
          New to OpsPilot? <Link to="/register">Create an engineer account</Link>
        </p>
      </section>
    </main>
  )
}
