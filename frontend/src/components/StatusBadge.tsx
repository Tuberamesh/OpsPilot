import type {
  DocumentStatus,
  IncidentSeverity,
  IncidentStatus,
  InvestigationStatus,
} from '../api/types'

type StatusValue = DocumentStatus | IncidentSeverity | IncidentStatus | InvestigationStatus

export function StatusBadge({ value }: { value: StatusValue }) {
  return (
    <span className={`status-badge status-badge--${value}`}>
      <span className="status-badge__dot" aria-hidden="true" />
      {value.replaceAll('_', ' ')}
    </span>
  )
}
