import { apiClient } from './client'

export interface HealthResponse {
  status: 'ok' | 'alive' | 'ready' | 'not_ready'
  version: string
}

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await apiClient.get<HealthResponse>('/health')
  return response.data
}
