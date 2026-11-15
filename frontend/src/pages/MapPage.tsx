import { useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { ErrorBoundary } from '../components/ErrorBoundary'
import { JourneysView } from '../components/JourneysView'
import { MapLegend } from '../components/MapLegend'
import { MapView } from '../components/MapView'
import { NearbyStops } from '../components/NearbyStops'
import { PlannerForm } from '../components/PlannerForm'
import { VoicePanel, VoiceTrigger } from '../components/VoiceAssistant'
import { useMapPlanner } from '../hooks/useMapPlanner'
import { useVoiceAssistant } from '../hooks/useVoiceAssistant'
import { NOW } from '../lib/departure'
import { variantSegments } from '../lib/mapGeometry'
import { matchRoute } from '../lib/router'
import { toLocalInputValue } from '../lib/time'
import { RouteDetailPage } from './RouteDetailPage'
import type { RouteMapPreview } from './RouteDetailPage'
import { RouteEditorPage } from './RouteEditorPage'
import { RoutesPage } from './RoutesPage'

const isId = (value: string) => /^\d+$/.test(value)

interface Props {
  navigate: (to: string) => void
  embeddedHeader?: ReactNode
  currentPath?: string
}

/** Główny ekran z mapą, planerem „skąd → dokąd” oraz widokiem „Moje trasy” w jednym interfejsie. */
export function MapPage({ navigate, embeddedHeader, currentPath = '/' }: Props) {
  const [routePreview, setRoutePreview] = useState<RouteMapPreview | null>(null)
  // Wybór propozycji asystenta zastępuje cały formularz: remontujemy go, żeby znikł też niezatwierdzony tekst
  // wpisany wcześniej w polach (np. w „Przez”), a nie tylko wybrane miejsca.
  const [formKey, setFormKey] = useState(0)

  const detail = matchRoute(currentPath, '/trasy/:id')
  const edit = matchRoute(currentPath, '/trasy/:id/edytuj')
  let routesView: ReactNode = null
  if (currentPath === '/trasy') {
    routesView = <RoutesPage />
  } else if (currentPath === '/trasy/nowa') {
    routesView = <RouteEditorPage navigate={navigate} onRoutePreview={setRoutePreview} />
  } else if (edit && isId(edit.id)) {
    routesView = (
      <RouteEditorPage
        key={edit.id}
        id={Number(edit.id)}
        navigate={navigate}
        onRoutePreview={setRoutePreview}
      />
    )
  } else if (detail && isId(detail.id)) {
    routesView = (
      <RouteDetailPage
        key={detail.id}
        id={Number(detail.id)}
        navigate={navigate}
        onRoutePreview={setRoutePreview}
      />
    )
  }
  const isRoutesMode = routesView !== null
  const activePreview = isRoutesMode ? routePreview : null
  const planner = useMapPlanner(
    navigate,
    isRoutesMode ? (activePreview?.variant ?? null) : undefined,
  )
  const previewSegments = useMemo(
    () =>
      activePreview?.variant && activePreview.origin && activePreview.destination
        ? variantSegments(activePreview.variant, activePreview.origin, activePreview.destination)
        : [],
    [activePreview],
  )
  const previewSecondarySegments = useMemo(() => {
    const from = activePreview?.origin
    const to = activePreview?.destination
    const extras = activePreview?.secondaryVariants
    if (!from || !to || !extras || extras.length === 0) return []
    return extras.flatMap((candidate) => variantSegments(candidate, from, to))
  }, [activePreview])
  const previewFitKey = activePreview
    ? [
        activePreview.origin?.lat,
        activePreview.origin?.lon,
        activePreview.via?.lat,
        activePreview.via?.lon,
        activePreview.destination?.lat,
        activePreview.destination?.lon,
        activePreview.variant?.leave_at ?? '',
      ]
        .filter((part) => part !== undefined && part !== '')
        .join('|')
    : ''

  let nearbyTarget: { lat: number; lon: number; subtitle?: string } | null = null
  if (!planner.to && !planner.outside) {
    if (planner.me) {
      nearbyTarget = { lat: planner.me[0], lon: planner.me[1] }
    } else if (planner.from) {
      nearbyTarget = {
        lat: planner.from.lat,
        lon: planner.from.lon,
        subtitle: 'Wokół punktu startu',
      }
    }
  }

  const nearbyElement = nearbyTarget && (
    <NearbyStops
      lat={nearbyTarget.lat}
      lon={nearbyTarget.lon}
      subtitle={nearbyTarget.subtitle}
      onUseLocation={!planner.me || planner.outside ? planner.locate : undefined}
      locating={planner.locating}
    />
  )

  const assistant = useVoiceAssistant({
    here: planner.me,
    onPick: ({ origin, via, destination, depart_in_minutes }) => {
      const place = (p: { label: string; lat: number; lon: number }) => ({
        label: p.label,
        lat: p.lat,
        lon: p.lon,
      })
      planner.setFrom(place(origin))
      planner.setVia(via ? place(via) : null)
      planner.setTo(place(destination))
      setFormKey((key) => key + 1)
      // Czasy w propozycji liczono dla tej godziny wyjścia, więc planer ma szukać dla tej samej.
      planner.setChoice(
        depart_in_minutes > 0
          ? {
              mode: 'custom',
              custom: toLocalInputValue(new Date(Date.now() + depart_in_minutes * 60_000)),
            }
          : NOW,
      )
      if (isRoutesMode) navigate('/')
    },
  })

  return (
    <div className="map-page">
      <MapView
        origin={activePreview ? activePreview.origin : planner.from}
        via={activePreview ? (activePreview.via ?? null) : planner.via}
        destination={activePreview ? activePreview.destination : planner.to}
        userLocation={planner.me}
        segments={activePreview ? previewSegments : planner.segments}
        secondarySegments={activePreview ? previewSecondarySegments : planner.secondarySegments}
        stops={planner.stops}
        vehicles={planner.vehicles.vehicles}
        fitKey={activePreview ? previewFitKey : planner.fitKey}
        onMapClick={planner.pick}
        onViewChange={(bounds, zoom) => planner.setView({ bounds, zoom })}
      />

      <section
        className={`planner planner--${planner.sheetMode}${
          assistant.open ? ' planner--dimmed planner--voice' : ''
        }`}
        aria-label="Planer trasy"
      >
        <button
          type="button"
          className="planner__grabber"
          aria-label="Zmień wysokość panelu planera"
          aria-expanded={planner.sheetMode === 'full'}
          onClick={planner.cycleSheet}
          onTouchStart={planner.onGrabStart}
          onTouchEnd={planner.onGrabEnd}
        >
          <span className="planner__grabber-pill" aria-hidden="true" />
          <span className="sr-only">
            {planner.sheetMode === 'full' ? 'Zwiń panel' : 'Rozwiń panel'}
          </span>
        </button>

        {embeddedHeader ? (
          <header
            className="site-header--embedded panel-header"
            onClick={(event) => {
              // Nawigacja „Mapa” / „Moje trasy” ma działać także przy otwartym asystencie: zamykamy go,
              // żeby użytkownik zobaczył wybraną kartę (sam zmieniony adres nie zdejmuje nakładki).
              if (assistant.open && (event.target as HTMLElement).closest('nav a')) {
                assistant.closePanel()
              }
            }}
          >
            {embeddedHeader}
            <VoiceTrigger assistant={assistant} />
          </header>
        ) : (
          <div className="panel-header--assistant-only">
            <VoiceTrigger assistant={assistant} />
          </div>
        )}

        <div className="planner__stage">
          <div className="planner__body" inert={assistant.open || undefined}>
            <div className="planner__scroll scroller">
              {isRoutesMode ? (
                <div className="planner__routes-view">
                  <ErrorBoundary key={currentPath}>{routesView}</ErrorBoundary>
                </div>
              ) : (
                <div>
                  <PlannerForm
                    key={formKey}
                    from={planner.from}
                    via={planner.via}
                    to={planner.to}
                    onFromChange={planner.setFrom}
                    onViaChange={planner.setVia}
                    onToChange={planner.setTo}
                    onLocate={planner.locate}
                    locating={planner.locating}
                    onSwap={planner.swap}
                    choice={planner.choice}
                    onChoiceChange={planner.setChoice}
                    sameStartEnd={planner.sameStartEnd}
                    sameVia={planner.sameVia}
                    outside={planner.outside}
                    compactHints
                  />

                  {!planner.to && (
                    <p className="muted planner__empty">
                      Wybierz cel, a pokażę warianty przejazdu z przesiadkami i kiedy wyjść.
                    </p>
                  )}
                  <JourneysView
                    state={planner.result}
                    selected={planner.active}
                    onSelect={(variant) =>
                      planner.setSelected(Math.max(0, planner.variants.indexOf(variant)))
                    }
                  />
                  {planner.result.data && planner.variants.length > 0 && (
                    <div className="actions">
                      <button
                        type="button"
                        className="button button--ghost"
                        onClick={planner.save}
                        disabled={planner.saving}
                      >
                        {planner.saving ? 'Zapisuję…' : 'Zapisz jako moją trasę'}
                      </button>
                      {planner.saveError && (
                        <span className="field__error">{planner.saveError}</span>
                      )}
                    </div>
                  )}
                  {nearbyElement}
                </div>
              )}
              <div className="planner__tools">
                <label className="toggle">
                  <input
                    type="checkbox"
                    checked={planner.showAll}
                    onChange={(event) => planner.setShowAll(event.target.checked)}
                  />
                  <span>Pokaż wszystkie pojazdy w widoku</span>
                  {planner.vehicles.vehicles.length > 0 && (
                    <span className="live-count">{planner.vehicles.vehicles.length} na mapie</span>
                  )}
                </label>
                {planner.vehicles.unavailable && (
                  <p className="muted planner__unavailable" role="status">
                    Pozycje pojazdów chwilowo niedostępne.
                  </p>
                )}
              </div>
              <p className="muted planner__credit">
                Dane: ZTM Gdańsk (otwarte dane), mapa © OpenStreetMap. Dojście pieszo to szacunek,
                nie nawigacja.
              </p>
            </div>

            <MapLegend
              className="map-hud map-hud--panel"
              vehicleCount={planner.vehicles.vehicles.length}
            />
          </div>

          {assistant.open && <VoicePanel assistant={assistant} />}
        </div>
      </section>
    </div>
  )
}
