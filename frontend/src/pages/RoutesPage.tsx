import { useRef } from 'react'
import { api } from '../api/client'
import type { SavedRoute } from '../api/types'
import { EmptyState, ErrorMessage, Skeleton } from '../components/StateViews'
import { useAsync } from '../hooks/useAsync'
import { useVisible } from '../hooks/useVisible'
import { createLimiter } from '../lib/limiter'
import { routeSubtitle } from '../lib/routeText'
import { formatClock } from '../lib/time'
import { pickRecommended } from '../lib/variants'

// Lista może mieć kilkadziesiąt tras, a każde wyszukiwanie jest kosztowne: do serwera idą najwyżej 2 naraz.
const limitJourneyRequests = createLimiter(2)

/** „Wyjdź o…” dla jednej trasy; montowane dopiero, gdy wiersz jest blisko ekranu. */
function RouteSummary({ route }: { route: SavedRoute }) {
  const journeys = useAsync(
    (signal) =>
      limitJourneyRequests(async () => {
        if (signal.aborted) throw new DOMException('Aborted', 'AbortError')
        return api.routeJourneys(route.id, undefined, signal)
      }),
    [route.id],
  )
  const best = journeys.data ? pickRecommended(journeys.data.variants) : undefined

  let summary = <span className="muted">Szukam połączeń…</span>
  if (journeys.error) summary = <span className="muted">{journeys.error.message}</span>
  else if (journeys.data && best)
    summary = (
      <>
        <span className="route-row__leave">Wyjdź o {formatClock(best.leave_at)}</span>
        <span className="muted"> · przyjazd {formatClock(best.arrive_at)}</span>
      </>
    )
  else if (journeys.data)
    summary = <span className="muted">Brak połączeń w najbliższym czasie</span>
  return summary
}

function RouteRow({ route }: { route: SavedRoute }) {
  const ref = useRef<HTMLLIElement>(null)
  // Wyszukiwanie jest kosztowne: przy długiej liście liczymy tylko trasy, które użytkownik widzi.
  const visible = useVisible(ref)
  const subtitle = routeSubtitle(route)

  return (
    <li ref={ref}>
      <a className="route-row" href={`#/trasy/${route.id}`}>
        <span className="route-row__name">{route.name}</span>
        {subtitle && <span className="route-row__places muted">{subtitle}</span>}
        <span className="route-row__summary">
          {visible ? (
            <RouteSummary route={route} />
          ) : (
            <span className="muted">Szukam połączeń…</span>
          )}
        </span>
      </a>
    </li>
  )
}

export function RoutesPage() {
  const routes = useAsync((signal) => api.listRoutes(signal), [])

  return (
    <section>
      <div className="page-head">
        <h1>Moje trasy</h1>
        <a className="button" href="#/trasy/nowa">
          Nowa trasa
        </a>
      </div>
      {routes.loading && !routes.data && <Skeleton />}
      {routes.error && <ErrorMessage error={routes.error} onRetry={routes.reload} />}
      {routes.data && routes.data.length === 0 && (
        <EmptyState title="Dodaj pierwszą trasę">
          <p>Zapisz trasę, którą jeździsz najczęściej, a aplikacja podpowie, kiedy wyjść.</p>
          <a className="button" href="#/trasy/nowa">
            Dodaj trasę
          </a>
        </EmptyState>
      )}
      {routes.data && routes.data.length > 0 && (
        <ul className="route-list">
          {routes.data.map((route) => (
            <RouteRow key={route.id} route={route} />
          ))}
        </ul>
      )}
    </section>
  )
}
