import { useEffect, useState } from 'react'
import { fetchHealth } from '../api/health'

type ConnectionState = 'checking' | 'online' | 'offline'

export function BackendStatus() {
  const [state, setState] = useState<ConnectionState>('checking')

  useEffect(() => {
    let active = true

    const checkHealth = async () => {
      try {
        await fetchHealth()
        if (active) setState('online')
      } catch {
        if (active) setState('offline')
      }
    }

    void checkHealth()
    const intervalId = window.setInterval(() => void checkHealth(), 30_000)

    return () => {
      active = false
      window.clearInterval(intervalId)
    }
  }, [])

  const label = {
    checking: 'Checking API',
    online: 'API online',
    offline: 'API unavailable',
  }[state]

  return (
    <div
      className={`backend-status backend-status--${state}`}
      role="status"
      aria-live="polite"
    >
      <span className="backend-status__dot" aria-hidden="true" />
      {label}
    </div>
  )
}
