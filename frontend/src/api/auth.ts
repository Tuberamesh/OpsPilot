import { apiClient } from './client'
import type { AuthResponse, User } from './types'

export async function register(
  payload: { email: string; password: string },
): Promise<User> {
  const response = await apiClient.post<AuthResponse>('/auth/register', payload)
  return response.data.user
}

export async function login(
  payload: { email: string; password: string },
): Promise<User> {
  const response = await apiClient.post<AuthResponse>('/auth/login', payload)
  return response.data.user
}

export async function fetchCurrentUser(): Promise<User> {
  const response = await apiClient.get<User>('/auth/me')
  return response.data
}

export async function logout(): Promise<void> {
  await apiClient.post('/auth/logout')
}

export async function fetchAdminUsers(): Promise<User[]> {
  const response = await apiClient.get<User[]>('/admin/users')
  return response.data
}

export async function createAdminUser(payload: {
  email: string
  password: string
  role: User['role']
}): Promise<User> {
  const response = await apiClient.post<User>('/admin/users', payload)
  return response.data
}

export async function updateAdminUser(
  userId: string,
  payload: { role?: User['role']; is_active?: boolean },
): Promise<User> {
  const response = await apiClient.patch<User>(`/admin/users/${userId}`, payload)
  return response.data
}
