import { EmptyState } from '../components/StateViews'

export function NotFoundPage() {
  return (
    <EmptyState title="Nie znaleziono takiej strony">
      <p>Sprawdź adres albo wróć do swoich tras.</p>
      <a className="button" href="#/trasy">
        Moje trasy
      </a>
    </EmptyState>
  )
}
