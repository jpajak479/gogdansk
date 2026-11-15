import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, api } from '../api/client'
import type { Place } from '../api/types'
import { PlaceField } from '../components/PlaceField'
import { ErrorMessage, Skeleton } from '../components/StateViews'
import { validateRoute } from '../lib/validation'
import type { RouteErrors } from '../lib/validation'
import type { RouteMapPreview } from './RouteDetailPage'

interface Props {
  id?: number
  navigate: (to: string) => void
  onRoutePreview?: (preview: RouteMapPreview | null) => void
}

export function RouteEditorPage({ id, navigate, onRoutePreview }: Props) {
  const [name, setName] = useState('')
  const [origin, setOrigin] = useState<Place | null>(null)
  const [via, setVia] = useState<Place | null>(null)
  const [viaOpen, setViaOpen] = useState(false)
  const [destination, setDestination] = useState<Place | null>(null)
  const [errors, setErrors] = useState<RouteErrors>({})
  const [submitError, setSubmitError] = useState<ApiError | null>(null)
  const [loadError, setLoadError] = useState<ApiError | null>(null)
  const [saving, setSaving] = useState(false)

  const [loading, setLoading] = useState(id !== undefined)
  const showVia = viaOpen || Boolean(via)

  useEffect(() => {
    if (!onRoutePreview) return
    onRoutePreview({ origin, via, destination, variant: null })
    return () => onRoutePreview(null)
  }, [onRoutePreview, origin, via, destination])

  useEffect(() => {
    if (id === undefined) return
    const controller = new AbortController()
    api
      .getRoute(id, controller.signal)
      .then((route) => {
        if (controller.signal.aborted) return
        setName(route.name)
        setOrigin(route.origin)
        setVia(route.via ?? null)
        setViaOpen(Boolean(route.via))
        setDestination(route.destination)
        setLoading(false)
      })
      .catch((error: ApiError) => {
        if (controller.signal.aborted) return
        setLoadError(error)
        setLoading(false)
      })
    return () => controller.abort()
  }, [id])

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const found = validateRoute(name, origin, destination, via)
    setErrors(found)
    if (Object.keys(found).length > 0 || !origin || !destination) return
    setSaving(true)
    setSubmitError(null)
    const input = { name: name.trim(), origin, ...(via ? { via } : {}), destination }
    const request = id === undefined ? api.createRoute(input) : api.updateRoute(id, input)
    request
      .then((saved) => navigate(`/trasy/${saved.id}`))
      .catch((error: ApiError) => setSubmitError(error))
      .finally(() => setSaving(false))
  }

  if (loadError) return <ErrorMessage error={loadError} />
  if (loading) return <Skeleton rows={2} />

  return (
    <section>
      <p className="panel-back-link">
        <a href="#/trasy">← Moje trasy</a>
      </p>
      <h1>{id === undefined ? 'Nowa trasa' : 'Edytuj trasę'}</h1>
      <form onSubmit={submit} noValidate>
        <div className="field">
          <label className="field__label" htmlFor="route-name">
            Nazwa trasy
          </label>
          <input
            id="route-name"
            type="text"
            required
            maxLength={80}
            value={name}
            aria-invalid={errors.name ? true : undefined}
            aria-describedby={errors.name ? 'route-name-error' : undefined}
            onChange={(event) => setName(event.target.value)}
          />
          {errors.name && (
            <p id="route-name-error" className="field__error">
              <span role="img" aria-label="Błąd">
                ⚠
              </span>{' '}
              {errors.name}
            </p>
          )}
        </div>
        <PlaceField
          label="Skąd"
          value={origin}
          onChange={setOrigin}
          error={errors.origin}
          allowLocation
        />
        {showVia ? (
          <div className="composer__via-row">
            <PlaceField
              label="Przez"
              value={via}
              onChange={setVia}
              error={errors.via}
              hint="Przystanek lub miejsce pośrednie"
            />
            <button
              type="button"
              className="button button--ghost composer__via-remove"
              onClick={() => {
                setVia(null)
                setViaOpen(false)
              }}
              aria-label="Usuń punkt pośredni"
            >
              Usuń
            </button>
          </div>
        ) : (
          <div className="composer__via-trigger">
            <button
              type="button"
              className="button button--ghost composer__add-via"
              onClick={() => setViaOpen(true)}
            >
              + Dodaj punkt pośredni
            </button>
          </div>
        )}
        <PlaceField
          label="Dokąd"
          value={destination}
          onChange={setDestination}
          error={errors.destination}
        />
        {submitError && <ErrorMessage error={submitError} />}
        <div className="actions">
          <button type="submit" className="button" disabled={saving}>
            {saving ? 'Zapisuję…' : 'Zapisz trasę'}
          </button>
          <a className="button button--ghost" href={id === undefined ? '#/trasy' : `#/trasy/${id}`}>
            Anuluj
          </a>
        </div>
      </form>
    </section>
  )
}
