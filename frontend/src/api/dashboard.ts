import { apiClient } from './client'
import type { DashboardActivity, DashboardSummary } from './types'

export async function fetchDashboardSummary(): Promise<DashboardSummary> {
  const response = await apiClient.get<DashboardSummary>('/dashboard/summary')
  return response.data
}

export async function fetchDashboardActivity(): Promise<DashboardActivity> {
  const response = await apiClient.get<DashboardActivity>('/dashboard/activity')
  return response.data
}
