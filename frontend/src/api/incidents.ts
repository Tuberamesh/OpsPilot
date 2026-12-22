import { apiClient } from './client'
import type {
  Incident,
  IncidentPayload,
  PaginatedIncidents,
} from './types'

export interface IncidentFilters {
  page?: number
  page_size?: number
  severity?: string
  status?: string
  q?: string
}

export async function fetchIncidents(
  filters: IncidentFilters = {},
): Promise<PaginatedIncidents> {
  const response = await apiClient.get<PaginatedIncidents>('/incidents', {
    params: filters,
  })
  return response.data
}

export async function fetchIncident(incidentId: string): Promise<Incident> {
  const response = await apiClient.get<Incident>(`/incidents/${incidentId}`)
  return response.data
}

export async function createIncident(payload: IncidentPayload): Promise<Incident> {
  const response = await apiClient.post<Incident>('/incidents', payload)
  return response.data
}
