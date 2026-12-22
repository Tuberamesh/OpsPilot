import { useCallback, useEffect, useState, type FormEvent } from 'react'
import {
  createAdminUser,
  fetchAdminUsers,
  updateAdminUser,
} from '../api/auth'
import { getApiErrorMessage } from '../api/errors'
import type { User, UserRole } from '../api/types'
import { useAuth } from '../auth/useAuth'
import { EmptyState, ErrorState, LoadingState } from '../components/Feedback'
import { SectionHeading } from '../components/SectionHeading'

const roles: UserRole[] = ['admin', 'engineer', 'viewer']

function isUserRole(value: string): value is UserRole {
  return roles.some((role) => role === value)
}

export function AdminUsersPage() {
  const { user: currentUser } = useAuth()
  const [users, setUsers] = useState<User[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<UserRole>('engineer')
  const [saving, setSaving] = useState(false)

  const loadUsers = useCallback(async () => {
    try {
      setUsers(await fetchAdminUsers())
      setError(null)
    } catch (loadError: unknown) {
      setError(getApiErrorMessage(loadError, 'Could not load users.'))
    } finally {
      setLoading(false)
    }
  }, [])

  function retryUsers() {
    setLoading(true)
    setError(null)
    void loadUsers()
  }

  useEffect(() => {
    // Load the authorized account list when the administrator opens this page.
    // oxlint-disable-next-line react/set-state-in-effect
    void loadUsers()
  }, [loadUsers])

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setActionError(null)
    setSaving(true)
    try {
      await createAdminUser({ email, password, role })
      setEmail('')
      setPassword('')
      await loadUsers()
    } catch (createError: unknown) {
      setActionError(getApiErrorMessage(createError, 'Could not create this user.'))
    } finally {
      setSaving(false)
    }
  }

  async function changeRole(target: User, nextRole: UserRole) {
    setActionError(null)
    try {
      const updated = await updateAdminUser(target.id, { role: nextRole })
      setUsers((current) => current.map((item) => item.id === updated.id ? updated : item))
    } catch (updateError: unknown) {
      setActionError(getApiErrorMessage(updateError, 'Could not update this role.'))
    }
  }

  async function toggleActive(target: User) {
    setActionError(null)
    try {
      const updated = await updateAdminUser(target.id, { is_active: !target.is_active })
      setUsers((current) => current.map((item) => item.id === updated.id ? updated : item))
    } catch (updateError: unknown) {
      setActionError(getApiErrorMessage(updateError, 'Could not update this account.'))
    }
  }

  return (
    <div className="page-stack">
      <SectionHeading
        eyebrow="ADMINISTRATION"
        title="User access"
        description="Manage account roles and active status. Role changes revoke existing sessions."
      />
      {actionError && <div className="form-error" role="alert">{actionError}</div>}
      <section className="panel" aria-labelledby="create-user-heading">
        <h2 id="create-user-heading">Create user</h2>
        <form className="form-panel admin-user-form" onSubmit={handleCreate}>
          <div className="form-field">
            <label htmlFor="admin-user-email">Email</label>
            <input
              id="admin-user-email"
              type="email"
              autoComplete="off"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              maxLength={254}
              required
            />
          </div>
          <div className="form-field">
            <label htmlFor="admin-user-password">Temporary password</label>
            <input
              id="admin-user-password"
              type="password"
              autoComplete="new-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              minLength={12}
              maxLength={256}
              required
            />
          </div>
          <div className="form-field">
            <label htmlFor="admin-user-role">Role</label>
            <select
              id="admin-user-role"
              value={role}
              onChange={(event) => {
                if (isUserRole(event.target.value)) {
                  setRole(event.target.value)
                }
              }}
            >
              {roles.map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
          </div>
          <button className="button button--primary" type="submit" disabled={saving}>
            {saving ? 'Creating…' : 'Create user'}
          </button>
        </form>
      </section>
      <section className="panel" aria-labelledby="user-list-heading">
        <h2 id="user-list-heading">Accounts</h2>
        {loading ? (
          <LoadingState label="Loading users" />
        ) : error ? (
          <ErrorState message={error} onRetry={retryUsers} />
        ) : users.length === 0 ? (
          <EmptyState title="No users found" description="Create an account to begin." />
        ) : (
          <div className="admin-user-list">
            {users.map((item) => (
              <article className="admin-user-row" key={item.id}>
                <div>
                  <strong>{item.email}</strong>
                  <span>{item.is_active ? 'Active' : 'Disabled'}</span>
                </div>
                <label>
                  <span className="sr-only">Role for {item.email}</span>
                  <select
                    value={item.role}
                    disabled={item.id === currentUser?.id}
                    onChange={(event) => {
                      const nextRole = event.target.value
                      if (isUserRole(nextRole)) {
                        void changeRole(item, nextRole)
                      }
                    }}
                  >
                    {roles.map((value) => <option key={value} value={value}>{value}</option>)}
                  </select>
                </label>
                <button
                  className="button button--secondary"
                  type="button"
                  disabled={item.id === currentUser?.id}
                  onClick={() => void toggleActive(item)}
                >
                  {item.is_active ? 'Disable' : 'Enable'}
                </button>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}
