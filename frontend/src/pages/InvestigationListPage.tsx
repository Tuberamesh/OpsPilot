import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { getApiErrorMessage } from '../api/errors'
import { useAuth } from '../auth/useAuth'
import { fetchInvestigations } from '../api/investigations'
import type { PaginatedInvestigations } from '../api/types'
import { EmptyState, ErrorState, LoadingState } from '../components/Feedback'
import { SectionHeading } from '../components/SectionHeading'
import { StatusBadge } from '../components/StatusBadge'
import { formatDate } from '../utils/date'

interface SearchFilters {
  q: string
  severity: string
  status: string
  page: number
}

const emptyResult: PaginatedInvestigations = {
  items: [],
  total: 0,
  page: 1,
  page_size: 20,
  pages: 0,
}

export function InvestigationListPage() {
  const { user } = useAuth()
  const [result, setResult] = useState<PaginatedInvestigations>(emptyResult)
  const [draft, setDraft] = useState({ q: '', severity: '', status: '' })
  const [filters, setFilters] = useState<SearchFilters>({ ...draft, page: 1 })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let active = true
    fetchInvestigations({
      q: filters.q || undefined,
      severity: filters.severity || undefined,
      status: filters.status || undefined,
      page: filters.page,
      page_size: 20,
    })
      .then((data) => {
        if (active) setResult(data)
      })
      .catch((loadError: unknown) => {
        if (active) setError(getApiErrorMessage(loadError, 'Could not load investigations.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [filters, reloadKey])

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setError(null)
    setFilters({ ...draft, q: draft.q.trim(), page: 1 })
  }

  function changePage(page: number) {
    setLoading(true)
    setError(null)
    setFilters((current) => ({ ...current, page }))
  }

  function retryInvestigations() {
    setLoading(true)
    setError(null)
    setReloadKey((key) => key + 1)
  }

  return (
    <div className="page-stack">
      <SectionHeading
        eyebrow="WORKSPACE"
        title="Investigations"
        description="Review investigation runs and their incident context."
        action={user?.role !== 'viewer' ? (
          <Link className="button button--primary" to="/incidents/new">
            New incident
          </Link>
        ) : undefined}
      />

      <form className="filter-toolbar" aria-label="Filter investigations" onSubmit={handleSearch}>
        <div className="filter-search">
          <label className="sr-only" htmlFor="investigation-search">
            Search investigations
          </label>
          <input
            id="investigation-search"
            value={draft.q}
            onChange={(event) => setDraft((current) => ({ ...current, q: event.target.value }))}
            placeholder="Search incident title"
          />
        </div>
        <div>
          <label className="sr-only" htmlFor="investigation-severity">
            Filter by severity
          </label>
          <select
            id="investigation-severity"
            value={draft.severity}
            onChange={(event) =>
              setDraft((current) => ({ ...current, severity: event.target.value }))
            }
          >
            <option value="">All severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </div>
        <div>
          <label className="sr-only" htmlFor="investigation-status">
            Filter by status
          </label>
          <select
            id="investigation-status"
            value={draft.status}
            onChange={(event) =>
              setDraft((current) => ({ ...current, status: event.target.value }))
            }
          >
            <option value="">All statuses</option>
            <option value="queued">Queued</option>
            <option value="running">Running</option>
            <option value="completed">Completed</option>
            <option value="partial">Partial</option>
            <option value="failed">Failed</option>
          </select>
        </div>
        <button className="button button--secondary" type="submit">Search</button>
      </form>

      {loading && <LoadingState label="Loading investigations" />}
      {error && (
        <ErrorState
          message={error}
          onRetry={retryInvestigations}
        />
      )}
      {!loading && !error && result.items.length === 0 && (
        <div className="panel">
          <EmptyState
            title={result.total === 0 && !filters.q && !filters.severity && !filters.status
              ? 'No investigation runs yet'
              : 'No investigations match these filters'}
            description="Investigation runs will appear here when an investigation is started for an incident."
          />
        </div>
      )}
      {!loading && !error && result.items.length > 0 && (
        <div className="panel table-panel">
          <div className="table-caption">
            <span>{result.total} investigation{result.total === 1 ? '' : 's'}</span>
            <span>Page {result.page} of {Math.max(result.pages, 1)}</span>
          </div>
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Incident</th>
                  <th scope="col">Severity</th>
                  <th scope="col">Status</th>
                  <th scope="col">Affected service</th>
                  <th scope="col">Started</th>
                  <th scope="col"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {result.items.map((investigation) => (
                  <tr key={investigation.id}>
                    <td>{investigation.incident_title}</td>
                    <td>
                      {investigation.severity && (
                        <StatusBadge value={investigation.severity} />
                      )}
                    </td>
                    <td><StatusBadge value={investigation.status} /></td>
                    <td>{investigation.affected_service}</td>
                    <td>{formatDate(investigation.started_at)}</td>
                    <td>
                      <Link
                        className="table-action-link"
                        to={`/investigations/${investigation.id}`}
                        aria-label={`View ${investigation.incident_title}`}
                      >
                        View
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="pagination">
            <button
              className="button button--secondary"
              type="button"
              disabled={filters.page <= 1 || loading}
              onClick={() => changePage(filters.page - 1)}
            >
              Previous
            </button>
            <span>Page {result.page} of {Math.max(result.pages, 1)}</span>
            <button
              className="button button--secondary"
              type="button"
              disabled={filters.page >= result.pages || loading}
              onClick={() => changePage(filters.page + 1)}
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
