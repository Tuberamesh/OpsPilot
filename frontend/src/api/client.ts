import axios from 'axios'

const apiBaseUrl =
  import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'

export const apiClient = axios.create({
  baseURL: apiBaseUrl,
  timeout: 5000,
  withCredentials: true,
  headers: {
    Accept: 'application/json',
  },
})

apiClient.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    if (
      axios.isAxiosError(error)
      && error.response?.status === 401
      && !error.config?.url?.includes('/auth/login')
      && !error.config?.url?.includes('/auth/register')
    ) {
      window.dispatchEvent(new Event('opspilot:session-expired'))
    }
    return Promise.reject(error)
  },
)
