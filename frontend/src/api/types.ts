export type IncidentSeverity = 'low' | 'medium' | 'high' | 'critical'
export type IncidentStatus = 'open' | 'investigating' | 'resolved' | 'closed'
export type InvestigationStatus = 'queued' | 'running' | 'completed' | 'partial' | 'failed'
export type DocumentStatus = 'processing' | 'indexed' | 'failed'
export type UserRole = 'admin' | 'engineer' | 'viewer'

export interface User {
  id: string
  email: string
  role: UserRole
  is_active: boolean
  created_at: string
}

export interface AuthResponse {
  user: User
}

export interface KnowledgeDocument {
  id: string
  original_filename: string
  media_type: string
  file_extension: string
  size_bytes: number
  checksum: string
  status: DocumentStatus
  embedding_model: string | null
  chunk_count: number
  processing_error: string | null
  created_at: string
  updated_at: string
}

export interface PaginatedDocuments {
  items: KnowledgeDocument[]
  total: number
  page: number
  page_size: number
  pages: number
}

export interface KnowledgeSearchResult {
  chunk_id: string
  document_id: string
  document_name: string
  text: string
  page_number: number | null
  section: string | null
  score: number
}

export interface KnowledgeSearchResponse {
  query: string
  results: KnowledgeSearchResult[]
}

export interface IncidentListItem {
  id: string
  title: string
  severity: IncidentSeverity
  status: IncidentStatus
  affected_service: string
  created_at: string
  updated_at: string
}

export interface Incident extends IncidentListItem {
  description: string
  investigations: Investigation[]
  audit_logs: AuditLog[]
}

export interface Investigation {
  id: string
  incident_id: string
  status: InvestigationStatus
  started_at: string
  completed_at: string | null
  summary: string | null
  current_stage: string | null
  stage_status: Record<string, string>
  error: string | null
  updated_at: string
  incident_title?: string
  severity?: IncidentSeverity
  affected_service?: string
}

export interface InvestigationDetail extends Investigation {
  incident_description: string
}

export interface InvestigationStatusResponse {
  id: string
  status: InvestigationStatus
  current_stage: string | null
  stage_status: Record<string, string>
  error: string | null
  updated_at: string
}

export interface InvestigationEvidence {
  id: string
  source_type: 'log' | 'document' | 'database'
  source_name: string
  content: string
  page_number: number | null
  section: string | null
  score: number | null
  observed_at: string | null
}

export interface InvestigationFinding {
  finding_id: string
  description: string
  evidence_ids: string[]
  source_type: 'log' | 'document' | 'database' | 'mixed' | 'unknown'
  source_types: ('log' | 'document' | 'database')[]
  supporting_sources: {
    evidence_id: string
    source_type: 'log' | 'document' | 'database'
    source_identifier: string
    excerpt: string
  }[]
  classification:
    | 'confirmed'
    | 'supported_hypothesis'
    | 'unverified_hypothesis'
    | 'unknown'
  confidence: 'high' | 'medium' | 'low' | 'none'
  verification_status: 'verified' | 'supported' | 'unverified' | 'unknown'
  inference: string | null
  contradictory_evidence_ids: string[]
  rejection_reason: string | null
}

export interface InvestigationLogFinding extends InvestigationFinding {
  pattern_type:
    | 'repeated_error'
    | 'retry_budget_exhausted'
    | 'connection_pool_saturation'
    | 'authentication_rejection'
    | 'high_latency'
}

export interface InvestigationReportData {
  incident_summary: string
  incident_category:
    | 'payments'
    | 'database'
    | 'authentication'
    | 'performance'
    | 'background_job'
    | 'other'
    | 'unclassified'
  severity: IncidentSeverity
  affected_service: string
  investigation_steps: {
    stage: string
    status: 'completed' | 'failed' | 'skipped'
    details: string
    duration_ms?: number | null
    retry_count?: number
    error_category?: string | null
    model_identifier?: string | null
    evidence_count?: number
    retrieved_chunk_ids?: string[]
    started_at?: string | null
    completed_at?: string | null
  }[]
  log_findings: InvestigationLogFinding[]
  evidence_collected: InvestigationEvidence[]
  confirmed_facts: InvestigationFinding[]
  probable_root_cause: string | null
  root_cause_evidence_ids: string[]
  root_cause_finding: InvestigationFinding | null
  hypotheses: InvestigationFinding[]
  unverified_hypotheses: InvestigationFinding[]
  unknown_information: InvestigationFinding[]
  contradictory_evidence_ids: string[]
  confidence: 'high' | 'medium' | 'low' | 'none'
  recommended_actions: string[]
  unresolved_questions: string[]
  final_status: 'completed' | 'partial'
}

export interface InvestigationReport {
  id: string
  investigation_id: string
  schema_version: string
  created_at: string
  report: InvestigationReportData
}

export interface AuditLog {
  id: string
  action: string
  resource_type: string
  resource_id: string
  details: Record<string, unknown>
  created_at: string
}

export interface PaginatedIncidents {
  items: IncidentListItem[]
  total: number
  page: number
  page_size: number
  pages: number
}

export interface PaginatedInvestigations {
  items: Investigation[]
  total: number
  page: number
  page_size: number
  pages: number
}

export interface DashboardSummary {
  total_incidents: number
  open_incidents: number
  critical_incidents: number
  resolved_incidents: number
  severity_distribution: Record<IncidentSeverity, number>
  recent_incidents: IncidentListItem[]
}

export interface DashboardActivityItem {
  id: string
  action: string
  resource_type: string
  resource_id: string
  details: Record<string, unknown>
  created_at: string
  incident_title: string | null
  severity: IncidentSeverity | null
}

export interface DashboardActivity {
  items: DashboardActivityItem[]
}

export interface IncidentPayload {
  title: string
  description: string
  severity: IncidentSeverity
  affected_service: string
}
