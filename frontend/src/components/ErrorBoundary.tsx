import { Component } from 'react'
import type { ReactNode } from 'react'

interface Props {
  children: ReactNode
}

interface State {
  failed: boolean
}

/**
 * Błąd w renderowaniu strony nie wygasza całej aplikacji do białego ekranu: zostaje nagłówek z nawigacją
 * i komunikat z możliwością odświeżenia. React sam zapisuje szczegóły błędu w konsoli.
 */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { failed: false }

  static getDerivedStateFromError(): State {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="empty" role="alert">
        <h1>Coś poszło nie tak</h1>
        <p>Ten widok nie mógł się wyświetlić. Odśwież stronę albo wróć do mapy.</p>
        <div className="actions">
          <button type="button" className="button" onClick={() => window.location.reload()}>
            Odśwież stronę
          </button>
          <a className="button button--ghost" href="#/">
            Mapa
          </a>
        </div>
      </div>
    )
  }
}
