import axios from 'axios'

interface ApiErrorBody {
  error?: {
    message?: string
  }
  detail?: string
}

export function getApiErrorMessage(error: unknown, fallback: string): string {
  if (axios.isAxiosError<ApiErrorBody>(error)) {
    return (
      error.response?.data?.error?.message ??
      error.response?.data?.detail ??
      error.message ??
      fallback
    )
  }
  if (error instanceof Error) return error.message
  return fallback
}
