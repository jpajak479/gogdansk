import type { ReactNode } from 'react'
import type { ApiError } from '../api/client'

export function ErrorMessage({ error, onRetry }: { error: ApiError; onRetry?: () => void }) {
  return (
    <div className="notice notice--error" role="alert">
      <p>
        <span role="img" aria-label="Błąd">
          ⚠
        </span>{' '}
        {error.message}
      </p>
      {onRetry && (
        <button type="button" className="button button--ghost" onClick={onRetry}>
          Spróbuj ponownie
        </button>
      )}
    </div>
  )
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <h2>{title}</h2>
      {children}
    </div>
  )
}

export function Skeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="skeleton" role="status" aria-label="Ładowanie">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="skeleton__row" />
      ))}
    </div>
  )
}
