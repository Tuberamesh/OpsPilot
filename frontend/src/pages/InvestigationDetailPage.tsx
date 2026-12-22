import { AlertTriangle, ArrowLeft, CircleCheck, CircleDashed, CircleX } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { getApiErrorMessage } from '../api/errors'
import {
  fetchInvestigation,
  fetchInvestigationReport,
  fetchInvestigationStatus,
} from '../api/investigations'
import type {
  InvestigationDetail,
  InvestigationEvidence,
  InvestigationFinding,
  InvestigationLogFinding,
  InvestigationReport,
  InvestigationStatusResponse,
} from '../api/types'
import { ErrorState, LoadingState } from '../components/Feedback'
import { SectionHeading } from '../components/SectionHeading'
import { StatusBadge } from '../components/StatusBadge'
import { formatDate } from '../utils/date'

const stageLabels: Record<string, string> = {
  incident_intake: 'Incident intake',
  log_analysis: 'Log analysis',
  knowledge_retrieval: 'Knowledge retrieval',
  database_investigation: 'Database investigation',
  evidence_aggregation: 'Evidence aggregation',
  root_cause_analysis: 'Root cause analysis',
  report_generation: 'Report generation',
}

const stageOrder = Object.keys(stageLabels)

function isActive(status: InvestigationStatusResponse['status']) {
  return status === 'queued' || status === 'running'
}

function FindingList({
  title,
  findings,
  evidence,
}: {
  title: string
  findings: (InvestigationFinding | InvestigationLogFinding)[]
  evidence: InvestigationEvidence[]
}) {
  if (findings.length === 0) return null
  const sources = new Map(evidence.map((item) => [item.id, item.source_name]))
  return (
    <div className="investigation-findings">
      <h3>{title}</h3>
      <ul>
        {findings.map((finding, index) => (
          <li key={'finding_id' in finding ? finding.finding_id : `${title}-${index}`}>
            {'pattern_type' in finding && (
              <span className="investigation-finding__type">
                {finding.pattern_type.replaceAll('_', ' ')}
              </span>
            )}
            {'classification' in finding && (
              <span className={`finding-classification finding-classification--${finding.classification}`}>
                {finding.classification.replaceAll('_', ' ')}
              </span>
            )}
            <p>{finding.description}</p>
            {'inference' in finding && finding.inference && (
              <p className="investigation-finding__inference">
                Inference: {finding.inference}
              </p>
            )}
            {'rejection_reason' in finding && finding.rejection_reason && (
              <p className="investigation-finding__warning">
                Withheld from established findings: {finding.rejection_reason}
              </p>
            )}
            <div className="evidence-citations">
              {finding.evidence_ids.map((evidenceId) => (
                <a
                  key={evidenceId}
                  href={`#${encodeURIComponent(`evidence-${evidenceId}`)}`}
                >
                  {sources.get(evidenceId) ?? evidenceId}
                </a>
              ))}
            </div>
            {'supporting_sources' in finding && finding.supporting_sources.length > 0 && (
              <details className="finding-support">
                <summary>Verified source excerpts ({finding.supporting_sources.length})</summary>
                {finding.supporting_sources.map((source) => (
                  <blockquote key={source.evidence_id}>
                    <a href={`#${encodeURIComponent(`evidence-${source.evidence_id}`)}`}>
                      {source.source_identifier} · {source.source_type}
                    </a>
                    <p>{source.excerpt}</p>
                  </blockquote>
                ))}
              </details>
            )}
            {'contradictory_evidence_ids' in finding
              && finding.contradictory_evidence_ids.length > 0 && (
                <p className="investigation-finding__warning">
                  Contradictory evidence was detected. Review the cited records before acting.
                </p>
              )}
          </li>
        ))}
      </ul>
    </div>
  )
}

function EvidenceGroup({
  title,
  items,
}: {
  title: string
  items: InvestigationEvidence[]
}) {
  if (items.length === 0) return null
  return (
    <section className="investigation-evidence-group">
      <h3>{title}</h3>
      <div className="investigation-evidence-list">
        {items.map((item) => (
          <article
            className="investigation-evidence"
            id={`evidence-${item.id}`}
            key={item.id}
          >
            <div className="investigation-evidence__heading">
              <strong>{item.source_name}</strong>
              {item.observed_at && (
                <time dateTime={item.observed_at}>{formatDate(item.observed_at)}</time>
              )}
            </div>
            {(item.page_number || item.section) && (
              <p className="investigation-evidence__metadata">
                {item.section}
                {item.section && item.page_number ? ' · ' : ''}
                {item.page_number ? `Page ${item.page_number}` : ''}
              </p>
            )}
            <p className="investigation-evidence__content">{item.content}</p>
          </article>
        ))}
      </div>
    </section>
  )
}

export function InvestigationDetailPage() {
  const { investigationId } = useParams()
  const [investigation, setInvestigation] = useState<InvestigationDetail | null>(null)
  const [status, setStatus] = useState<InvestigationStatusResponse | null>(null)
  const [report, setReport] = useState<InvestigationReport | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [statusError, setStatusError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let active = true
    const request = investigationId
      ? fetchInvestigation(investigationId)
      : Promise.reject(new Error('Investigation identifier is missing.'))
    request
      .then((data) => {
        if (active) setInvestigation(data)
      })
      .catch((loadError: unknown) => {
        if (active) {
          setError(getApiErrorMessage(loadError, 'Could not load this investigation.'))
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [investigationId, reloadKey])

  useEffect(() => {
    if (!investigationId) return
    const id = investigationId
    let active = true
    let timer: ReturnType<typeof setTimeout> | undefined

    async function refreshStatus() {
      try {
        const current = await fetchInvestigationStatus(id)
        if (!active) return
        setStatus(current)
        setStatusError(null)
        if (isActive(current.status)) {
          timer = setTimeout(() => void refreshStatus(), 1200)
          return
        }
        try {
          setReport(await fetchInvestigationReport(id))
        } catch (reportFailure: unknown) {
          setStatusError(
            getApiErrorMessage(reportFailure, 'The investigation report is not available.'),
          )
        }
      } catch (statusFailure: unknown) {
        if (active) {
          setStatusError(
            getApiErrorMessage(statusFailure, 'Could not load investigation progress.'),
          )
        }
      }
    }
    void refreshStatus()
    return () => {
      active = false
      if (timer) clearTimeout(timer)
    }
  }, [investigationId, reloadKey])

  function retry() {
    setLoading(true)
    setError(null)
    setStatusError(null)
    setStatus(null)
    setReport(null)
    setReloadKey((key) => key + 1)
  }

  const stageStatuses = status?.stage_status ?? investigation?.stage_status ?? {}
  const evidence = report?.report.evidence_collected ?? []
  const isPartial = status?.status === 'partial' || report?.report.final_status === 'partial'

  return (
    <div className="page-stack">
      <SectionHeading
        eyebrow="INVESTIGATION"
        title={investigation?.incident_title ?? 'Investigation details'}
        description="Live stage status and evidence-backed findings from a read-only run."
        action={
          <Link className="button button--secondary" to="/investigations">
            <ArrowLeft size={15} aria-hidden="true" />
            All investigations
          </Link>
        }
      />
      {loading && <LoadingState label="Loading investigation" />}
      {error && !investigation && <ErrorState message={error} onRetry={retry} />}
      {statusError && <ErrorState message={statusError} onRetry={retry} />}
      {!loading && investigation && (
        <>
          {error && <ErrorState message={error} onRetry={retry} />}
          <section className="panel investigation-context">
            <div>
              <div className="panel-heading">
                <div>
                  <h2>Incident context</h2>
                  <p>{investigation.affected_service}</p>
                </div>
                <StatusBadge value={status?.status ?? investigation.status} />
              </div>
              <p className="investigation-context__description">
                {investigation.incident_description}
              </p>
            </div>
            <div className="investigation-context__meta">
              <span>Started {formatDate(investigation.started_at)}</span>
              <span>Updated {formatDate(status?.updated_at ?? investigation.updated_at)}</span>
              <Link to={`/incidents/${investigation.incident_id}`}>View incident</Link>
            </div>
          </section>

          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>Investigation progress</h2>
                <p>
                  {status?.current_stage
                    ? `Current stage: ${stageLabels[status.current_stage] ?? status.current_stage}`
                    : isActive(status?.status ?? investigation.status)
                      ? 'Waiting for a worker to begin.'
                      : 'Stage execution has ended.'}
                </p>
              </div>
            </div>
            <ol className="investigation-stage-list">
              {stageOrder.map((stage) => {
                const stageStatus = stageStatuses[stage] ?? 'pending'
                const stageDetails = report?.report.investigation_steps.find(
                  (item) => item.stage === stage,
                )
                const stageDiagnostics = stageDetails && [
                  stageDetails.details,
                  stageDetails.duration_ms != null
                    ? `${stageDetails.duration_ms} ms`
                    : null,
                  stageDetails.retry_count
                    ? `${stageDetails.retry_count} retry`
                    : null,
                  stageDetails.error_category
                    ? `Error: ${stageDetails.error_category}`
                    : null,
                  stageDetails.model_identifier
                    ? `Model: ${stageDetails.model_identifier}`
                    : null,
                  stageDetails.evidence_count != null
                    ? `${stageDetails.evidence_count} evidence item(s)`
                    : null,
                ].filter(Boolean).join(' · ')
                const Icon = stageStatus === 'completed'
                  ? CircleCheck
                  : stageStatus === 'failed'
                    ? CircleX
                    : CircleDashed
                return (
                  <li key={stage}>
                    <Icon
                      size={17}
                      className={`investigation-stage__icon investigation-stage__icon--${stageStatus}`}
                      aria-hidden="true"
                    />
                    <span>{stageLabels[stage]}</span>
                    <span className={`stage-indicator stage-indicator--${stageStatus}`}>
                      {stageStatus.replaceAll('_', ' ')}
                    </span>
                    {stageDiagnostics && (
                      <span className="investigation-stage__details">{stageDiagnostics}</span>
                    )}
                  </li>
                )
              })}
            </ol>
            {isPartial && (
              <p className="investigation-warning" role="status">
                <AlertTriangle size={16} aria-hidden="true" />
                This run is partial. Review failed stages and unresolved questions before acting.
              </p>
            )}
            {status?.error && (
              <p className="investigation-error" role="alert">{status.error}</p>
            )}
            {isActive(status?.status ?? investigation.status) && (
              <div className="investigation-polling">
                <LoadingState label="Refreshing investigation progress" />
              </div>
            )}
          </section>

          {report && (
            <>
              <section className="panel investigation-report">
                <div className="panel-heading">
                  <div>
                    <h2>Investigation report</h2>
                    <p>
                      {report.report.incident_category.replaceAll('_', ' ')}
                      {' · '}
                      {report.report.affected_service}
                    </p>
                  </div>
                  <div className="investigation-report__confidence">
                    Qualitative confidence: <strong>{report.report.confidence}</strong>
                    <span>Not a calibrated probability.</span>
                  </div>
                </div>
                <p className="investigation-report__summary">{report.report.incident_summary}</p>
                <div className="investigation-report__cause">
                  <h3>Probable root cause</h3>
                  <p>
                    {report.report.probable_root_cause
                      ?? 'No root cause could be established from the available evidence.'}
                  </p>
                  {report.report.root_cause_finding && (
                    <>
                      <span className="finding-classification">
                        {report.report.root_cause_finding.classification.replaceAll('_', ' ')}
                      </span>
                      <FindingList
                        title="Root cause evidence references"
                        findings={[report.report.root_cause_finding]}
                        evidence={evidence}
                      />
                    </>
                  )}
                </div>
                <FindingList
                  title="Log analysis patterns"
                  findings={report.report.log_findings}
                  evidence={evidence}
                />
                <FindingList
                  title="Confirmed facts"
                  findings={report.report.confirmed_facts}
                  evidence={evidence}
                />
                <FindingList
                  title="Hypotheses"
                  findings={report.report.hypotheses}
                  evidence={evidence}
                />
                <FindingList
                  title="Unverified hypotheses (not established root causes)"
                  findings={report.report.unverified_hypotheses}
                  evidence={evidence}
                />
                <FindingList
                  title="Unknown or missing information"
                  findings={report.report.unknown_information}
                  evidence={evidence}
                />
                {report.report.contradictory_evidence_ids.length > 0 && (
                  <div className="investigation-findings">
                    <h3>Contradictory evidence</h3>
                    <p>These records conflict with one or more proposed findings.</p>
                    <div className="evidence-citations">
                      {report.report.contradictory_evidence_ids.map((evidenceId) => (
                        <a
                          key={evidenceId}
                          href={`#${encodeURIComponent(`evidence-${evidenceId}`)}`}
                        >
                          {evidence.find((item) => item.id === evidenceId)?.source_name
                            ?? evidenceId}
                        </a>
                      ))}
                    </div>
                  </div>
                )}
                <div className="investigation-report__columns">
                  <div>
                    <h3>Recommended actions</h3>
                    {report.report.recommended_actions.length > 0 ? (
                      <ul>
                        {report.report.recommended_actions.map((action) => (
                          <li key={action}>{action}</li>
                        ))}
                      </ul>
                    ) : <p>No recommendations were supported by the current evidence.</p>}
                  </div>
                  <div>
                    <h3>Unresolved questions</h3>
                    {report.report.unresolved_questions.length > 0 ? (
                      <ul>
                        {report.report.unresolved_questions.map((question) => (
                          <li key={question}>{question}</li>
                        ))}
                      </ul>
                    ) : <p>No additional questions were recorded.</p>}
                  </div>
                </div>
              </section>

              <section className="panel">
                <div className="panel-heading">
                  <div>
                    <h2>Evidence collected</h2>
                    <p>Source references and content returned by the connected tools.</p>
                  </div>
                  <span>{evidence.length} item{evidence.length === 1 ? '' : 's'}</span>
                </div>
                {evidence.length === 0 ? (
                  <p className="investigation-empty">No source evidence was returned.</p>
                ) : (
                  <div className="investigation-evidence-groups">
                    <EvidenceGroup
                      title="Application logs"
                      items={evidence.filter((item) => item.source_type === 'log')}
                    />
                    <EvidenceGroup
                      title="Technical documentation"
                      items={evidence.filter((item) => item.source_type === 'document')}
                    />
                    <EvidenceGroup
                      title="Database findings"
                      items={evidence.filter((item) => item.source_type === 'database')}
                    />
                  </div>
                )}
              </section>
            </>
          )}
        </>
      )}
    </div>
  )
}
