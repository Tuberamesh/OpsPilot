import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchDashboardActivity, fetchDashboardSummary } from './api/dashboard'
import { fetchCurrentUser, login as loginRequest } from './api/auth'
import { createIncident, fetchIncident } from './api/incidents'
import {
  fetchInvestigation,
  fetchInvestigationReport,
  fetchInvestigationStatus,
  fetchInvestigations,
  startInvestigation,
} from './api/investigations'
import {
  deleteKnowledgeDocument,
  fetchKnowledgeDocuments,
  searchKnowledge,
  uploadKnowledgeDocument,
} from './api/knowledge'
import type {
  DashboardActivity,
  DashboardSummary,
  Incident,
  InvestigationDetail,
  InvestigationReport,
  KnowledgeDocument,
  KnowledgeSearchResponse,
} from './api/types'
import App from './App'

vi.mock('./api/health', () => ({
  fetchHealth: vi.fn().mockResolvedValue({ status: 'ok', version: '0.1.0' }),
}))

vi.mock('./api/dashboard', () => ({
  fetchDashboardActivity: vi.fn(),
  fetchDashboardSummary: vi.fn(),
}))

vi.mock('./api/auth', () => ({
  fetchCurrentUser: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  register: vi.fn(),
  fetchAdminUsers: vi.fn(),
  createAdminUser: vi.fn(),
  updateAdminUser: vi.fn(),
}))

vi.mock('./api/incidents', () => ({
  createIncident: vi.fn(),
  fetchIncident: vi.fn(),
}))

vi.mock('./api/investigations', () => ({
  fetchInvestigation: vi.fn(),
  fetchInvestigationReport: vi.fn(),
  fetchInvestigationStatus: vi.fn(),
  fetchInvestigations: vi.fn(),
  startInvestigation: vi.fn(),
}))

vi.mock('./api/knowledge', () => ({
  deleteKnowledgeDocument: vi.fn(),
  fetchKnowledgeDocuments: vi.fn(),
  searchKnowledge: vi.fn(),
  uploadKnowledgeDocument: vi.fn(),
}))

const incidentListItem = {
  id: 'incident-1',
  title: 'Payment requests timing out',
  severity: 'critical' as const,
  status: 'open' as const,
  affected_service: 'payments-api',
  created_at: '2026-12-14T10:00:00Z',
  updated_at: '2026-12-14T10:00:00Z',
}

const summary: DashboardSummary = {
  total_incidents: 1,
  open_incidents: 1,
  critical_incidents: 1,
  resolved_incidents: 0,
  severity_distribution: { low: 0, medium: 0, high: 0, critical: 1 },
  recent_incidents: [incidentListItem],
}

const activity: DashboardActivity = {
  items: [{
    id: 'audit-1',
    action: 'incident.created',
    resource_type: 'incident',
    resource_id: 'incident-1',
    details: { fields: ['title'] },
    created_at: '2026-12-14T10:00:00Z',
    incident_title: 'Payment requests timing out',
    severity: 'critical',
  }],
}

const incident: Incident = {
  ...incidentListItem,
  description: 'Payment API requests are returning gateway timeouts.',
  investigations: [],
  audit_logs: [{
    id: 'audit-1',
    action: 'incident.created',
    resource_type: 'incident',
    resource_id: 'incident-1',
    details: { fields: ['title'] },
    created_at: '2026-12-14T10:00:00Z',
  }],
}

const investigationDetail: InvestigationDetail = {
  id: 'investigation-1',
  incident_id: incidentListItem.id,
  incident_title: incidentListItem.title,
  incident_description: 'Payment API requests are returning gateway timeouts.',
  severity: incidentListItem.severity,
  status: 'completed',
  affected_service: incidentListItem.affected_service,
  started_at: incidentListItem.created_at,
  completed_at: incidentListItem.updated_at,
  summary: 'Gateway requests failed with repeated 503 responses.',
  current_stage: null,
  stage_status: {
    incident_intake: 'completed',
    log_analysis: 'completed',
    knowledge_retrieval: 'completed',
    database_investigation: 'completed',
    evidence_aggregation: 'completed',
    root_cause_analysis: 'completed',
    report_generation: 'completed',
  },
  error: null,
  updated_at: incidentListItem.updated_at,
}

const investigationReport: InvestigationReport = {
  id: 'report-1',
  investigation_id: investigationDetail.id,
  schema_version: '1',
  created_at: incidentListItem.updated_at,
  report: {
    incident_summary: 'Payment gateway requests returned repeated HTTP 503 responses.',
    incident_category: 'payments',
    severity: 'critical',
    affected_service: 'payments-api',
    investigation_steps: [],
    log_findings: [{
      finding_id: 'finding-log',
      description: 'payments-api recorded repeated gateway failures.',
      evidence_ids: ['log:entry-1'],
      source_type: 'log',
      source_types: ['log'],
      supporting_sources: [{
        evidence_id: 'log:entry-1',
        source_type: 'log',
        source_identifier: 'payment-api.jsonl:2',
        excerpt: 'ERROR payments-api: Gateway request failed after bounded retries with HTTP 503',
      }],
      classification: 'confirmed',
      confidence: 'high',
      verification_status: 'verified',
      inference: null,
      contradictory_evidence_ids: [],
      rejection_reason: null,
      pattern_type: 'repeated_error',
    }],
    evidence_collected: [{
      id: 'log:entry-1',
      source_type: 'log',
      source_name: 'payment-api.jsonl:2',
      content: 'ERROR payments-api: Gateway request failed after bounded retries with HTTP 503',
      page_number: null,
      section: null,
      score: null,
      observed_at: incidentListItem.created_at,
    }],
    confirmed_facts: [{
      finding_id: 'finding-1',
      description: 'The payment gateway returned repeated 503 responses.',
      evidence_ids: ['log:entry-1'],
      source_type: 'log',
      source_types: ['log'],
      supporting_sources: [{
        evidence_id: 'log:entry-1',
        source_type: 'log',
        source_identifier: 'payment-api.jsonl:2',
        excerpt: 'ERROR payments-api: Gateway request failed after bounded retries with HTTP 503',
      }],
      classification: 'confirmed',
      confidence: 'high',
      verification_status: 'verified',
      inference: null,
      contradictory_evidence_ids: [],
      rejection_reason: null,
    }],
    probable_root_cause: 'The payment gateway returned repeated HTTP 503 responses.',
    root_cause_evidence_ids: ['log:entry-1'],
    root_cause_finding: {
      finding_id: 'finding-root',
      description: 'The payment gateway returned repeated HTTP 503 responses.',
      evidence_ids: ['log:entry-1'],
      source_type: 'log',
      source_types: ['log'],
      supporting_sources: [{
        evidence_id: 'log:entry-1',
        source_type: 'log',
        source_identifier: 'payment-api.jsonl:2',
        excerpt: 'ERROR payments-api: Gateway request failed after bounded retries with HTTP 503',
      }],
      classification: 'confirmed',
      confidence: 'high',
      verification_status: 'verified',
      inference: null,
      contradictory_evidence_ids: [],
      rejection_reason: null,
    },
    hypotheses: [],
    unverified_hypotheses: [{
      finding_id: 'finding-unverified',
      description: 'An upstream service may be unhealthy.',
      evidence_ids: ['log:entry-1'],
      source_type: 'unknown',
      source_types: [],
      supporting_sources: [],
      classification: 'unverified_hypothesis',
      confidence: 'none',
      verification_status: 'unverified',
      inference: 'This is not established by the available source.',
      contradictory_evidence_ids: [],
      rejection_reason: 'The source does not establish upstream health.',
    }],
    unknown_information: [{
      finding_id: 'finding-unknown',
      description: 'Upstream service health was not observed.',
      evidence_ids: [],
      source_type: 'unknown',
      source_types: [],
      supporting_sources: [],
      classification: 'unknown',
      confidence: 'none',
      verification_status: 'unknown',
      inference: null,
      contradictory_evidence_ids: [],
      rejection_reason: null,
    }],
    contradictory_evidence_ids: [],
    confidence: 'high',
    recommended_actions: ['Check gateway status and recent deployments.'],
    unresolved_questions: [],
    final_status: 'completed',
  },
}

const knowledgeDocument: KnowledgeDocument = {
  id: 'document-1',
  original_filename: 'payment-runbook.md',
  media_type: 'text/markdown',
  file_extension: '.md',
  size_bytes: 128,
  checksum: 'a'.repeat(64),
  status: 'indexed',
  embedding_model: 'sentence-transformers/all-MiniLM-L6-v2',
  chunk_count: 2,
  processing_error: null,
  created_at: '2026-12-14T10:00:00Z',
  updated_at: '2026-12-14T10:00:00Z',
}

beforeEach(() => {
  window.history.replaceState({}, '', '/')
  vi.mocked(fetchCurrentUser).mockResolvedValue({
    id: 'admin-1',
    email: 'admin@example.test',
    role: 'admin',
    is_active: true,
    created_at: '2026-12-14T10:00:00Z',
  })
  vi.mocked(fetchDashboardSummary).mockResolvedValue(summary)
  vi.mocked(fetchDashboardActivity).mockResolvedValue(activity)
  vi.mocked(fetchInvestigations).mockResolvedValue({
    items: [{
      id: 'investigation-1',
      incident_id: incidentListItem.id,
      incident_title: incidentListItem.title,
      severity: incidentListItem.severity,
      status: 'completed',
      affected_service: incidentListItem.affected_service,
      started_at: incidentListItem.created_at,
      completed_at: incidentListItem.updated_at,
      summary: 'Investigation completed.',
      current_stage: null,
      stage_status: {},
      error: null,
      updated_at: incidentListItem.updated_at,
    }],
    total: 1,
    page: 1,
    page_size: 20,
    pages: 1,
  })
  vi.mocked(fetchInvestigation).mockResolvedValue(investigationDetail)
  vi.mocked(fetchInvestigationStatus).mockResolvedValue({
    id: investigationDetail.id,
    status: 'completed',
    current_stage: null,
    stage_status: investigationDetail.stage_status,
    error: null,
    updated_at: investigationDetail.updated_at,
  })
  vi.mocked(fetchInvestigationReport).mockResolvedValue(investigationReport)
  vi.mocked(fetchIncident).mockResolvedValue(incident)
  vi.mocked(fetchKnowledgeDocuments).mockResolvedValue({
    items: [],
    total: 0,
    page: 1,
    page_size: 100,
    pages: 0,
  })
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('OpsPilot application', () => {
  it('signs in through the public login route and opens the protected workspace', async () => {
    window.history.replaceState({}, '', '/login')
    vi.mocked(fetchCurrentUser).mockRejectedValue(
      Object.assign(new Error('Unauthorized'), {
        isAxiosError: true,
        response: { status: 401 },
      }),
    )
    vi.mocked(loginRequest).mockResolvedValue({
      id: 'engineer-1',
      email: 'engineer@example.test',
      role: 'engineer',
      is_active: true,
      created_at: '2026-12-14T10:00:00Z',
    })
    render(<App />)

    fireEvent.change(await screen.findByLabelText('Email'), {
      target: { value: 'engineer@example.test' },
    })
    fireEvent.change(screen.getByLabelText('Password'), {
      target: { value: 'valid-test-password' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('heading', { name: 'Overview' })).toBeInTheDocument()
    expect(loginRequest).toHaveBeenCalledWith({
      email: 'engineer@example.test',
      password: 'valid-test-password',
    })
  })

  it('hides write controls and admin navigation for viewers', async () => {
    vi.mocked(fetchCurrentUser).mockResolvedValue({
      id: 'viewer-1',
      email: 'viewer@example.test',
      role: 'viewer',
      is_active: true,
      created_at: '2026-12-14T10:00:00Z',
    })
    window.history.replaceState({}, '', '/')
    render(<App />)

    expect(await screen.findByRole('heading', { name: 'Overview' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'New incident' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'User access' })).not.toBeInTheDocument()
    fireEvent.click(await screen.findByRole('link', { name: 'Knowledge Base' }))
    expect(await screen.findByRole('heading', { name: 'Search documents' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Add a document' })).not.toBeInTheDocument()

  })

  it('denies administrator routes to viewers', async () => {
    vi.mocked(fetchCurrentUser).mockResolvedValue({
      id: 'viewer-1',
      email: 'viewer@example.test',
      role: 'viewer',
      is_active: true,
      created_at: '2026-12-14T10:00:00Z',
    })
    window.history.replaceState({}, '', '/admin/users')
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Access denied' })).toBeInTheDocument()
  })

  it('renders dashboard metrics and data supplied by the API', async () => {
    render(<App />)

    expect(await screen.findAllByText('Payment requests timing out')).toHaveLength(2)
    expect(screen.getByRole('heading', { name: 'Total incidents' }).nextElementSibling)
      .toHaveTextContent('1')
    expect(await screen.findByText('API online')).toBeInTheDocument()
  })

  it('navigates to the knowledge base route', async () => {
    render(<App />)

    fireEvent.click(await screen.findByRole('link', { name: 'Knowledge Base' }))

    expect(
      await screen.findByRole('heading', { name: 'Knowledge Base' }),
    ).toBeInTheDocument()
    expect(await screen.findByText('No documents uploaded')).toBeInTheDocument()
  })

  it('shows a loading state while knowledge documents are pending', async () => {
    vi.mocked(fetchKnowledgeDocuments).mockReturnValue(new Promise(() => {}))
    render(<App />)
    fireEvent.click(await screen.findByRole('link', { name: 'Knowledge Base' }))

    expect(await screen.findByText('Loading knowledge documents')).toBeInTheDocument()
  })

  it('shows a recoverable error when the knowledge API is unavailable', async () => {
    vi.mocked(fetchKnowledgeDocuments).mockRejectedValue(new Error('Knowledge API unavailable'))
    render(<App />)
    fireEvent.click(await screen.findByRole('link', { name: 'Knowledge Base' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Knowledge API unavailable')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('uploads a document and renders semantic results from the API', async () => {
    const listedDocuments = {
      items: [knowledgeDocument],
      total: 1,
      page: 1,
      page_size: 100,
      pages: 1,
    }
    vi.mocked(fetchKnowledgeDocuments)
      .mockResolvedValueOnce({ items: [], total: 0, page: 1, page_size: 100, pages: 0 })
      .mockResolvedValueOnce(listedDocuments)
    vi.mocked(uploadKnowledgeDocument).mockResolvedValue(knowledgeDocument)
    const searchResponse: KnowledgeSearchResponse = {
      query: 'payment retries',
      results: [{
        chunk_id: 'chunk-1',
        document_id: knowledgeDocument.id,
        document_name: knowledgeDocument.original_filename,
        text: 'Reuse the idempotency key when retrying a payment request.',
        page_number: 1,
        section: 'Payment API',
        score: 0.82,
      }],
    }
    vi.mocked(searchKnowledge).mockResolvedValue(searchResponse)
    render(<App />)
    fireEvent.click(await screen.findByRole('link', { name: 'Knowledge Base' }))

    const file = new File(['Payment troubleshooting'], 'payment-runbook.md', {
      type: 'text/markdown',
    })
    fireEvent.change(await screen.findByLabelText('Select a document'), {
      target: { files: [file] },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Upload document' }))

    expect(await screen.findByText('payment-runbook.md', { selector: 'div' }))
      .toBeInTheDocument()
    expect(await screen.findByText(/was indexed into 2 chunks/)).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Search technical documents'), {
      target: { value: 'payment retries' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))

    expect(await screen.findByText('Reuse the idempotency key when retrying a payment request.'))
      .toBeInTheDocument()
    expect(searchKnowledge).toHaveBeenCalledWith('payment retries')
  })

  it('asks for confirmation before deleting a document', async () => {
    vi.mocked(fetchKnowledgeDocuments).mockResolvedValue({
      items: [knowledgeDocument],
      total: 1,
      page: 1,
      page_size: 100,
      pages: 1,
    })
    vi.mocked(deleteKnowledgeDocument).mockResolvedValue({
      deleted: true,
      storage_cleanup_warning: null,
    })
    render(<App />)
    fireEvent.click(await screen.findByRole('link', { name: 'Knowledge Base' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Delete payment-runbook.md' }))

    expect(screen.getByRole('alertdialog')).toHaveTextContent('Delete this document?')
    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }))

    expect(deleteKnowledgeDocument).toHaveBeenCalledWith(knowledgeDocument.id)
    expect(await screen.findByText('payment-runbook.md was deleted.')).toBeInTheDocument()
  })

  it('shows a dashboard error when its API request fails', async () => {
    vi.mocked(fetchDashboardSummary).mockRejectedValue(new Error('API unavailable'))
    render(<App />)

    expect(await screen.findByRole('alert')).toHaveTextContent('API unavailable')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('shows a loading state while dashboard data is pending', async () => {
    vi.mocked(fetchDashboardSummary).mockReturnValue(new Promise(() => {}))
    render(<App />)

    expect(await screen.findByText('Loading dashboard')).toBeInTheDocument()
  })

  it('loads an investigation report with source evidence', async () => {
    render(<App />)
    fireEvent.click(await screen.findByRole('link', { name: 'Investigations' }))

    fireEvent.click(await screen.findByRole('link', { name: 'View Payment requests timing out' }))

    expect(
      await screen.findByRole('heading', { name: 'Payment requests timing out' }),
    ).toBeInTheDocument()
    expect(await screen.findByText('Probable root cause')).toBeInTheDocument()
    expect(await screen.findByText('Check gateway status and recent deployments.'))
      .toBeInTheDocument()
    expect(await screen.findByText(/Payment gateway requests returned repeated HTTP 503/))
      .toBeInTheDocument()
    expect(await screen.findByText('repeated error')).toBeInTheDocument()
    fireEvent.click(screen.getAllByText('Verified source excerpts (1)')[0])
    expect(screen.getAllByText(
      'ERROR payments-api: Gateway request failed after bounded retries with HTTP 503',
    ).length).toBeGreaterThan(1)
    expect(await screen.findByRole('heading', {
      name: 'Unverified hypotheses (not established root causes)',
    })).toBeInTheDocument()
    expect(screen.getByText('An upstream service may be unhealthy.')).toBeInTheDocument()
    expect(screen.getByText('Not a calibrated probability.')).toBeInTheDocument()
  })

  it('starts an investigation from the incident details page', async () => {
    window.history.replaceState({}, '', '/incidents/incident-1')
    vi.mocked(startInvestigation).mockResolvedValue({
      ...investigationDetail,
      status: 'queued',
    })
    render(<App />)

    fireEvent.click(await screen.findByRole('button', { name: 'Start investigation' }))

    expect(startInvestigation).toHaveBeenCalledWith('incident-1')
    expect(await screen.findByRole('heading', { name: 'Investigation progress' }))
      .toBeInTheDocument()
    expect(fetchInvestigationStatus).toHaveBeenCalledWith('investigation-1')
  })

  it('passes investigation search and filters to the API', async () => {
    render(<App />)
    fireEvent.click(await screen.findByRole('link', { name: 'Investigations' }))
    await screen.findByText('Payment requests timing out')
    fireEvent.change(screen.getByLabelText('Search investigations'), {
      target: { value: '  payment  ' },
    })
    fireEvent.change(screen.getByLabelText('Filter by severity'), {
      target: { value: 'critical' },
    })
    fireEvent.change(screen.getByLabelText('Filter by status'), {
      target: { value: 'completed' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))

    await screen.findByText('Payment requests timing out')
    expect(fetchInvestigations).toHaveBeenLastCalledWith({
      q: 'payment',
      severity: 'critical',
      status: 'completed',
      page: 1,
      page_size: 20,
    })
  })

  it('validates trimmed incident inputs before sending a request', async () => {
    render(<App />)
    fireEvent.click(await screen.findByRole('link', { name: 'New incident' }))

    fireEvent.change(screen.getByLabelText('Incident title'), { target: { value: '  ' } })
    fireEvent.change(screen.getByLabelText('Description'), {
      target: { value: 'A valid length description.' },
    })
    fireEvent.change(screen.getByLabelText('Affected service'), {
      target: { value: 'payments-api' },
    })
    fireEvent.submit(screen.getByRole('form', { name: 'Create incident' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Title must contain at least 3 non-whitespace characters.',
    )
    expect(createIncident).not.toHaveBeenCalled()
  })
})
