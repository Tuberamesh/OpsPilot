import { AlertCircle, LoaderCircle } from 'lucide-react'

export function LoadingState({ label = 'Loading data' }: { label?: string }) {
  return (
    <div className="feedback-state" role="status" aria-label={label} aria-live="polite">
      <LoaderCircle size={18} className="feedback-state__spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string
  onRetry?: () => void
}) {
  return (
    <div className="error-state" role="alert">
      <AlertCircle size={18} aria-hidden="true" />
      <div>
        <strong>Unable to load this information</strong>
        <p>{message}</p>
        {onRetry && (
          <button className="text-button" type="button" onClick={onRetry}>
            Try again
          </button>
        )}
      </div>
    </div>
  )
}

export function EmptyState({
  title,
  description,
}: {
  title: string
  description: string
}) {
  return (
    <div className="empty-state">
      <h3>{title}</h3>
      <p>{description}</p>
    </div>
  )
}
