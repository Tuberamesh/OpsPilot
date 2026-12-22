import type { AxiosProgressEvent } from 'axios'
import { apiClient } from './client'
import type {
  KnowledgeDocument,
  KnowledgeSearchResponse,
  PaginatedDocuments,
} from './types'

export async function fetchKnowledgeDocuments(): Promise<PaginatedDocuments> {
  const response = await apiClient.get<PaginatedDocuments>('/knowledge/documents', {
    params: { page: 1, page_size: 100 },
  })
  return response.data
}

export async function uploadKnowledgeDocument(
  file: File,
  onProgress?: (progress: AxiosProgressEvent) => void,
): Promise<KnowledgeDocument> {
  const body = new FormData()
  body.append('file', file)
  const response = await apiClient.post<KnowledgeDocument>(
    '/knowledge/documents',
    body,
    {
      timeout: 180_000,
      onUploadProgress: onProgress,
    },
  )
  return response.data
}

export async function searchKnowledge(
  query: string,
): Promise<KnowledgeSearchResponse> {
  const response = await apiClient.post<KnowledgeSearchResponse>(
    '/knowledge/search',
    { query },
    { timeout: 180_000 },
  )
  return response.data
}

export async function deleteKnowledgeDocument(
  documentId: string,
): Promise<{ deleted: boolean; storage_cleanup_warning: string | null }> {
  const response = await apiClient.delete<{
    deleted: boolean
    storage_cleanup_warning: string | null
  }>(`/knowledge/documents/${documentId}`)
  return response.data
}
