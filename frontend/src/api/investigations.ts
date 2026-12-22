import { apiClient } from './client'
import type {
  Investigation,
  InvestigationDetail,
  InvestigationReport,
  InvestigationStatusResponse,
  PaginatedInvestigations,
} from './types'

export interface InvestigationFilters {
  page?: number
  page_size?: number
  severity?: string
  status?: string
  q?: string
}

export async function fetchInvestigations(
  filters: InvestigationFilters = {},
): Promise<PaginatedInvestigations> {
  const response = await apiClient.get<PaginatedInvestigations>('/investigations', {
    params: filters,
  })
  return response.data
}

export async function startInvestigation(incidentId: string): Promise<Investigation> {
  const response = await apiClient.post<Investigation>(
    `/incidents/${incidentId}/investigations`,
  )
  return response.data
}

export async function fetchInvestigation(
  investigationId: string,
): Promise<InvestigationDetail> {
  const response = await apiClient.get<InvestigationDetail>(
    `/investigations/${investigationId}`,
  )
  return response.data
}

export async function fetchInvestigationStatus(
  investigationId: string,
): Promise<InvestigationStatusResponse> {
  const response = await apiClient.get<InvestigationStatusResponse>(
    `/investigations/${investigationId}/status`,
  )
  return response.data
}

export async function fetchInvestigationReport(
  investigationId: string,
): Promise<InvestigationReport> {
  const response = await apiClient.get<InvestigationReport>(
    `/investigations/${investigationId}/report`,
  )
  return response.data
}
