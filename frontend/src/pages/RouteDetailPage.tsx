import { useEffect, useMemo, useState } from 'react'
import { api } from '../api/client'
import type { Place, Variant } from '../api/types'
import { JourneysView } from '../components/JourneysView'
import { RulesSection } from '../components/RulesSection'
import { ErrorMessage, Skeleton } from '../components/StateViews'
import { TimeControl } from '../components/TimeControl'
import { NOW, resolveDepartAt } from '../lib/departure'
import type { DepartureChoice } from '../lib/departure'
import { useAsync } from '../hooks/useAsync'
import type { ApiError } from '../api/client'
import { routeSubtitle } from '../lib/routeText'
import { pickRecommended } from '../lib/variants'

export interface RouteMapPreview {
  origin: Place | null
  via?: Place | null
  destination: Place | null
  variant: Variant | null
  secondaryVariants?: Variant[]
}

interface Props {
  id: number
  navigate: (to: string) => void
  onRoutePreview?: (preview: RouteMapPreview | null) => void
}

export function RouteDetailPage({ id, navigate, onRoutePreview }: Props) {
  const [choice, setChoice] = useState<DepartureChoice>(NOW)
  const [selected, setSelected] = useState(0)
  const [confirming, setConfirming] = useState(false)
  const [deleteError, setDeleteError] = useState<ApiError | null>(null)
  const departAt = resolveDepartAt(choice)
  const route = useAsync((signal) => api.getRoute(id, signal), [id])
  const journeys = useAsync(
    (signal) => api.routeJourneys(id, departAt, signal),
    [id, choice.mode, choice.custom],
  )

  const variants = useMemo(() => journeys.data?.variants ?? [], [journeys.data])
  const recommended = pickRecommended(variants)
  const activeIndex = variants[selected]
    ? selected
    : Math.max(0, variants.indexOf(recommended ?? variants[0]))
  const activeVariant = variants[activeIndex] ?? null

  useEffect(() => {
    if (!onRoutePreview || !route.data) return
    onRoutePreview({
      origin: route.data.origin,
      via: route.data.via ?? null,
      destination: route.data.destination,
      variant: activeVariant,
      secondaryVariants: variants.filter((_, index) => index !== activeIndex).slice(0, 4),
    })
    return () => onRoutePreview(null)
  }, [onRoutePreview, route.data, activeVariant, variants, activeIndex])

  const remove = () => {
    api
      .deleteRoute(id)
      .then(() => navigate('/trasy'))
      .catch((error: ApiError) => setDeleteError(error))
  }

  if (route.loading && !route.data) return <Skeleton />
  if (route.error) return <ErrorMessage error={route.error} onRetry={route.reload} />
  if (!route.data) return null
  const subtitle = routeSubtitle(route.data)

  return (
    <section>
      <p className="panel-back-link">
        <a href="#/trasy">← Moje trasy</a>
      </p>
      <div className="page-head">
        <div>
          <h1>{route.data.name}</h1>
          {subtitle && <p className="muted">{subtitle}</p>}
        </div>
        <a className="button button--ghost" href={`#/trasy/${id}/edytuj`}>
          Edytuj
        </a>
      </div>

      <TimeControl value={choice} onChange={setChoice} />
      <JourneysView
        state={journeys}
        selected={onRoutePreview ? activeVariant : undefined}
        onSelect={
          onRoutePreview
            ? (variant) => setSelected(Math.max(0, variants.indexOf(variant)))
            : undefined
        }
      />
      <RulesSection routeId={id} onChange={journeys.reload} />

      <div className="danger-zone">
        {deleteError && <ErrorMessage error={deleteError} />}
        {confirming ? (
          <p role="alert">
            Usunąć tę trasę?{' '}
            <button type="button" className="button button--danger" onClick={remove}>
              Tak, usuń
            </button>{' '}
            <button
              type="button"
              className="button button--ghost"
              onClick={() => setConfirming(false)}
            >
              Anuluj
            </button>
          </p>
        ) : (
          <button
            type="button"
            className="button button--ghost"
            onClick={() => setConfirming(true)}
          >
            Usuń trasę
          </button>
        )}
      </div>
    </section>
  )
}
