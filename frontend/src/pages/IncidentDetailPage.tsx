import { ArrowLeft, Play } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { fetchIncident } from '../api/incidents'
import { getApiErrorMessage } from '../api/errors'
import { useAuth } from '../auth/useAuth'
import { startInvestigation } from '../api/investigations'
import type { Incident } from '../api/types'
import { EmptyState, ErrorState, LoadingState } from '../components/Feedback'
import { SectionHeading } from '../components/SectionHeading'
import { StatusBadge } from '../components/StatusBadge'
import { formatDate } from '../utils/date'

export function IncidentDetailPage() {
  const { user } = useAuth()
  const { incidentId } = useParams()
  const navigate = useNavigate()
  const [incident, setIncident] = useState<Incident | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [startError, setStartError] = useState<string | null>(null)
  const [starting, setStarting] = useState(false)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let active = true
    const request = incidentId
      ? fetchIncident(incidentId)
      : Promise.reject(new Error('Incident identifier is missing.'))
    request
      .then((data) => {
        if (active) setIncident(data)
      })
      .catch((loadError: unknown) => {
        if (active) {
          setError(getApiErrorMessage(loadError, 'Could not load this incident.'))
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [incidentId, reloadKey])

  function retryIncident() {
    setLoading(true)
    setError(null)
    setReloadKey((key) => key + 1)
  }

  async function handleStartInvestigation() {
    if (!incidentId) return
    setStarting(true)
    setStartError(null)
    try {
      const investigation = await startInvestigation(incidentId)
      navigate(`/investigations/${investigation.id}`)
    } catch (startFailure: unknown) {
      setStartError(getApiErrorMessage(startFailure, 'Could not start the investigation.'))
    } finally {
      setStarting(false)
    }
  }

  return (
    <div className="page-stack">
      <SectionHeading
        eyebrow="INCIDENT"
        title={incident?.title ?? 'Incident details'}
        description="Incident information, investigations, and recorded changes."
        action={
          <Link className="button button--secondary" to="/investigations">
            <ArrowLeft size={15} aria-hidden="true" />
            All incidents
          </Link>
        }
      />
      {loading && <LoadingState label="Loading incident details" />}
      {error && (
        <ErrorState
          message={error}
          onRetry={retryIncident}
        />
      )}
      {!loading && !error && incident && (
        <>
          <section className="detail-grid">
            <article className="panel detail-main">
              <div className="panel-heading">
                <div>
                  <h2>Incident information</h2>
                  <p>Current incident context and impact.</p>
                </div>
                <StatusBadge value={incident.status} />
              </div>
              <dl className="detail-list">
                <div>
                  <dt>Severity</dt>
                  <dd><StatusBadge value={incident.severity} /></dd>
                </div>
                <div>
                  <dt>Affected service</dt>
                  <dd>{incident.affected_service}</dd>
                </div>
                <div>
                  <dt>Created</dt>
                  <dd>{formatDate(incident.created_at)}</dd>
                </div>
                <div>
                  <dt>Last updated</dt>
                  <dd>{formatDate(incident.updated_at)}</dd>
                </div>
              </dl>
              <div className="detail-description">
                <h3>Description</h3>
                <p>{incident.description}</p>
              </div>
            </article>
            <article className="panel">
              <div className="panel-heading">
                <div>
                  <h2>Investigations</h2>
                  <p>Read-only evidence gathering and root cause analysis.</p>
                </div>
                {user?.role !== 'viewer' && <button
                  className="button button--primary"
                  type="button"
                  onClick={handleStartInvestigation}
                  disabled={
                    starting
                    || incident.investigations.some(
                      (item) => item.status === 'queued' || item.status === 'running',
                    )
                  }
                >
                  <Play size={14} aria-hidden="true" />
                  {starting ? 'Starting...' : 'Start investigation'}
                </button>}
              </div>
              {startError && <p className="form-error" role="alert">{startError}</p>}
              {incident.investigations.length === 0 ? (
                <EmptyState
                  title="No investigation runs"
                  description="Start a read-only investigation to collect logs, runbooks, and authorized database evidence."
                />
              ) : (
                <ul className="record-list">
                  {incident.investigations.map((item) => (
                    <li key={item.id}>
                      <div>
                        <StatusBadge value={item.status} />
                        <time dateTime={item.started_at}>{formatDate(item.started_at)}</time>
                      </div>
                      {item.summary && <p>{item.summary}</p>}
                      <Link
                        className="table-action-link"
                        to={`/investigations/${item.id}`}
                      >
                        View investigation
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </article>
          </section>

          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>Audit history</h2>
                <p>Recorded changes associated with this incident.</p>
              </div>
            </div>
            {incident.audit_logs.length === 0 ? (
              <EmptyState title="No audit entries" description="No changes have been recorded." />
            ) : (
              <ul className="audit-list">
                {incident.audit_logs.map((entry) => (
                  <li key={entry.id}>
                    <span className="audit-list__action">{entry.action.replaceAll('.', ' ')}</span>
                    <span className="audit-list__details">
                      {Array.isArray(entry.details.fields)
                        ? `Fields: ${entry.details.fields.join(', ') || 'none'}`
                        : 'Incident record changed'}
                    </span>
                    <time dateTime={entry.created_at}>{formatDate(entry.created_at)}</time>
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
