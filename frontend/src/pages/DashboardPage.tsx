import { Activity, ArrowRight, Plus } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { fetchDashboardActivity, fetchDashboardSummary } from '../api/dashboard'
import { getApiErrorMessage } from '../api/errors'
import { useAuth } from '../auth/useAuth'
import type { DashboardActivity, DashboardSummary, IncidentSeverity } from '../api/types'
import { EmptyState, ErrorState, LoadingState } from '../components/Feedback'
import { SectionHeading } from '../components/SectionHeading'
import { StatusBadge } from '../components/StatusBadge'
import { formatDate } from '../utils/date'

const severityOrder: IncidentSeverity[] = ['critical', 'high', 'medium', 'low']

export function DashboardPage() {
  const { user } = useAuth()
  const [summary, setSummary] = useState<DashboardSummary | null>(null)
  const [activity, setActivity] = useState<DashboardActivity | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let active = true
    Promise.all([fetchDashboardSummary(), fetchDashboardActivity()])
      .then(([summaryData, activityData]) => {
        if (!active) return
        setSummary(summaryData)
        setActivity(activityData)
      })
      .catch((loadError: unknown) => {
        if (active) {
          setError(getApiErrorMessage(loadError, 'Could not load dashboard data.'))
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [reloadKey])

  function retryDashboard() {
    setLoading(true)
    setError(null)
    setReloadKey((key) => key + 1)
  }

  return (
    <div className="page-stack">
      <SectionHeading
        title="Overview"
        description="Incident status and recent operational activity."
        action={user?.role !== 'viewer' ? (
          <Link className="button button--primary" to="/incidents/new">
            <Plus size={16} aria-hidden="true" />
            New incident
          </Link>
        ) : undefined}
      />

      {loading && <LoadingState label="Loading dashboard" />}
      {error && (
        <ErrorState
          message={error}
          onRetry={retryDashboard}
        />
      )}
      {!loading && !error && summary && activity && (
        <>
          <section className="metric-grid" aria-label="Incident metrics">
            <MetricCard label="Total incidents" value={summary.total_incidents} />
            <MetricCard label="Open incidents" value={summary.open_incidents} />
            <MetricCard
              label="Critical incidents"
              value={summary.critical_incidents}
              emphasis="critical"
            />
            <MetricCard label="Resolved incidents" value={summary.resolved_incidents} />
          </section>

          <section className="dashboard-grid">
            <div className="panel recent-panel">
              <div className="panel-heading">
                <div>
                  <h2>Recent incidents</h2>
                  <p>Latest incidents recorded in OpsPilot.</p>
                </div>
                <Link className="inline-link" to="/investigations">
                  View all <ArrowRight size={14} aria-hidden="true" />
                </Link>
              </div>
              {summary.recent_incidents.length === 0 ? (
                <EmptyState
                  title="No incidents yet"
                  description="Create an incident to begin building your investigation history."
                />
              ) : (
                <div className="table-scroll">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th scope="col">Incident</th>
                        <th scope="col">Service</th>
                        <th scope="col">Severity</th>
                        <th scope="col">Status</th>
                        <th scope="col">Created</th>
                      </tr>
                    </thead>
                    <tbody>
                      {summary.recent_incidents.map((incident) => (
                        <tr key={incident.id}>
                          <td>
                            <Link
                              className="table-primary-link"
                              to={`/incidents/${incident.id}`}
                            >
                              {incident.title}
                            </Link>
                          </td>
                          <td>{incident.affected_service}</td>
                          <td><StatusBadge value={incident.severity} /></td>
                          <td><StatusBadge value={incident.status} /></td>
                          <td>{formatDate(incident.created_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="panel severity-panel">
              <div className="panel-heading">
                <div>
                  <h2>Severity distribution</h2>
                  <p>Current incident count by severity.</p>
                </div>
              </div>
              <div className="severity-list">
                {severityOrder.map((severity) => {
                  const count = summary.severity_distribution[severity]
                  const share =
                    summary.total_incidents === 0
                      ? 0
                      : Math.round((count / summary.total_incidents) * 100)
                  return (
                    <div className="severity-row" key={severity}>
                      <div className="severity-row__label">
                        <StatusBadge value={severity} />
                        <span>{count}</span>
                      </div>
                      <div
                        className="severity-track"
                        role="progressbar"
                        aria-label={`${severity} incidents`}
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={share}
                      >
                        <span
                          className={`severity-track__fill severity-track__fill--${severity}`}
                          style={{ width: `${share}%` }}
                        />
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          </section>

          <section className="panel activity-panel">
            <div className="panel-heading">
              <div>
                <h2>Incident activity</h2>
                <p>Recent recorded changes.</p>
              </div>
            </div>
            {activity.items.length === 0 ? (
              <EmptyState title="No activity recorded" description="Changes will appear here." />
            ) : (
              <ul className="activity-list">
                {activity.items.map((item) => (
                  <li className="activity-item" key={item.id}>
                    <span className="activity-item__icon" aria-hidden="true">
                      <Activity size={15} />
                    </span>
                    <div className="activity-item__body">
                      <strong>{activityLabel(item.action)}</strong>
                      {item.incident_title && <span>{item.incident_title}</span>}
                    </div>
                    <time dateTime={item.created_at}>{formatDate(item.created_at)}</time>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  )
}

function MetricCard({
  label,
  value,
  emphasis,
}: {
  label: string
  value: number
  emphasis?: 'critical'
}) {
  return (
    <article className={`metric-card${emphasis ? ` metric-card--${emphasis}` : ''}`}>
      <h2>{label}</h2>
      <p>{value.toLocaleString()}</p>
    </article>
  )
}

function activityLabel(action: string): string {
  return action.replaceAll('.', ' ').replaceAll('_', ' ')
}
