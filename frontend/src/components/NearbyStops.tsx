import { api } from '../api/client'
import { useAsync } from '../hooks/useAsync'
import { formatClock } from '../lib/time'
import { LineBadge } from './LineBadge'
import { ErrorMessage, Skeleton } from './StateViews'

interface Props {
  lat: number
  lon: number
  limit?: number
  subtitle?: string
  onUseLocation?: () => void
  locating?: boolean
}

function delayText(seconds: number | null): string | null {
  if (seconds === null) return null
  const minutes = Math.round(seconds / 60)
  if (minutes === 0) return 'o czasie'
  return minutes > 0 ? `+${minutes} min` : `${minutes} min`
}

/** Najbliższe przystanki od wskazanej lokalizacji: skąd, którą linią i za ile minut odjedziesz. */
export function NearbyStops({
  lat,
  lon,
  limit = 4,
  subtitle,
  onUseLocation,
  locating = false,
}: Props) {
  // Lokalizację zaokrąglamy do ok. 10 m, żeby drobne drgania GPS nie odpytywały API od nowa.
  const key = `${lat.toFixed(4)},${lon.toFixed(4)}`
  const state = useAsync((signal) => api.nearbyStops(lat, lon, 600, signal), [key])

  return (
    <section className="nearby" aria-labelledby="nearby-title">
      <div className="nearby__head">
        <div className="nearby__title-wrap">
          <h2 id="nearby-title">Przystanki w pobliżu</h2>
          {subtitle && <span className="nearby__subtitle muted">{subtitle}</span>}
        </div>
        <div className="nearby__actions">
          {onUseLocation && (
            <button
              type="button"
              className="button button--ghost button--small"
              onClick={onUseLocation}
              disabled={locating}
            >
              {locating ? 'Szukam GPS…' : 'Moja lokalizacja'}
            </button>
          )}
          <button
            type="button"
            className="button button--ghost button--small"
            onClick={state.reload}
          >
            Odśwież
          </button>
        </div>
      </div>
      {state.loading && !state.data && <Skeleton rows={2} />}
      {state.error && <ErrorMessage error={state.error} onRetry={state.reload} />}
      {state.data && state.data.length === 0 && (
        <p className="muted">W promieniu 600 m nie ma przystanków ZTM.</p>
      )}
      {state.data && state.data.length > 0 && state.data.every((stop) => stop.live === false) && (
        <p className="muted nearby__note" role="status">
          Czasy z rozkładu: dane na żywo są teraz niedostępne.
        </p>
      )}
      {state.data && state.data.length > 0 && (
        <ul className="nearby__list">
          {state.data.slice(0, limit).map((stop) => (
            <li key={stop.id} className="nearby__stop">
              <p className="nearby__name">
                <strong>{stop.name}</strong>{' '}
                <span className="muted nearby__distance">
                  {stop.distance_m} m, pieszo ok. {stop.walk_minutes} min
                </span>
              </p>
              {stop.departures.length === 0 ? (
                <p className="muted">Brak odjazdów w najbliższym czasie.</p>
              ) : (
                <ul className="nearby__departures">
                  {stop.departures.map((departure) => {
                    const delay =
                      departure.source === 'realtime' ? delayText(departure.delay_seconds) : null
                    return (
                      <li
                        key={`${departure.trip_id}-${departure.scheduled_at}`}
                        className="nearby__departure-row"
                      >
                        <LineBadge line={departure.line} kind={departure.kind} />{' '}
                        <span className="nearby__headsign">{departure.headsign}</span>{' '}
                        <span className="nearby__timing">
                          <span className="time nearby__countdown">
                            {departure.minutes_until <= 0
                              ? 'teraz'
                              : `za ${departure.minutes_until} min`}
                          </span>{' '}
                          <span className="muted nearby__clock">
                            ({formatClock(departure.expected_at)})
                          </span>
                        </span>
                        {delay ? (
                          <span className="chip chip--realtime" title="Dane na żywo ZTM (pomiar)">
                            na żywo, {delay}
                          </span>
                        ) : (
                          <span
                            className="chip chip--source chip--scheduled"
                            title="Godzina z rozkładu jazdy"
                          >
                            rozkład
                          </span>
                        )}
                      </li>
                    )
                  })}
                </ul>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
