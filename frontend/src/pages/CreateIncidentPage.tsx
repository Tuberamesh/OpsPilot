import { ArrowLeft } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { createIncident } from '../api/incidents'
import { getApiErrorMessage } from '../api/errors'
import type { IncidentPayload, IncidentSeverity } from '../api/types'
import { SectionHeading } from '../components/SectionHeading'

export function CreateIncidentPage() {
  const navigate = useNavigate()
  const [values, setValues] = useState<IncidentPayload>({
    title: '',
    description: '',
    severity: 'medium',
    affected_service: '',
  })
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  function updateField<K extends keyof IncidentPayload>(
    field: K,
    value: IncidentPayload[K],
  ) {
    setValues((current) => ({ ...current, [field]: value }))
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    const payload = {
      ...values,
      title: values.title.trim(),
      description: values.description.trim(),
      affected_service: values.affected_service.trim(),
    }
    if (payload.title.length < 3) {
      setError('Title must contain at least 3 non-whitespace characters.')
      return
    }
    if (payload.description.length < 10) {
      setError('Description must contain at least 10 non-whitespace characters.')
      return
    }
    if (!payload.affected_service) {
      setError('Affected service is required.')
      return
    }

    setSubmitting(true)
    try {
      const incident = await createIncident(payload)
      navigate(`/incidents/${incident.id}`)
    } catch (submitError) {
      setError(getApiErrorMessage(submitError, 'Could not create the incident.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="page-stack">
      <SectionHeading
        eyebrow="INCIDENTS"
        title="Create incident"
        description="Record an incident so your team can track the response."
      />
      <form className="form-panel" aria-label="Create incident" onSubmit={handleSubmit}>
        {error && <div className="form-error" role="alert">{error}</div>}
        <div className="form-field">
          <label htmlFor="incident-title">Incident title</label>
          <input
            id="incident-title"
            name="title"
            value={values.title}
            onChange={(event) => updateField('title', event.target.value)}
            placeholder="e.g. Payment API requests timing out"
            minLength={3}
            maxLength={200}
            required
          />
          <span className="field-hint">Use a short, descriptive summary.</span>
        </div>
        <div className="form-field">
          <label htmlFor="incident-description">Description</label>
          <textarea
            id="incident-description"
            name="description"
            value={values.description}
            onChange={(event) => updateField('description', event.target.value)}
            placeholder="Describe the symptoms, impact, and when they began."
            minLength={10}
            maxLength={20_000}
            rows={5}
            required
          />
        </div>
        <div className="form-row">
          <div className="form-field">
            <label htmlFor="incident-severity">Severity</label>
            <select
              id="incident-severity"
              name="severity"
              value={values.severity}
              onChange={(event) => {
                const value = event.target.value
                if (isIncidentSeverity(value)) updateField('severity', value)
              }}
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
          </div>
          <div className="form-field">
            <label htmlFor="incident-service">Affected service</label>
            <input
              id="incident-service"
              name="affected_service"
              value={values.affected_service}
              onChange={(event) => updateField('affected_service', event.target.value)}
              placeholder="e.g. payments-api"
              maxLength={120}
              required
            />
          </div>
        </div>
        <div className="form-actions">
          <Link className="button button--secondary" to="/investigations">
            <ArrowLeft size={15} aria-hidden="true" />
            Cancel
          </Link>
          <button className="button button--primary" type="submit" disabled={submitting}>
            {submitting ? 'Creating…' : 'Create incident'}
          </button>
        </div>
      </form>
    </div>
  )
}

function isIncidentSeverity(value: string): value is IncidentSeverity {
  return ['low', 'medium', 'high', 'critical'].includes(value)
}
