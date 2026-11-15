import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useRef } from 'react'
import type { Bounds, Place, StopGroup, Vehicle } from '../api/types'
import { useCurrentDesignVariant } from '../lib/designVariants'
import type { DesignVariantId } from '../lib/designVariants'
import { GDANSK_CENTER } from '../lib/mapGeometry'
import type { LatLng, Segment } from '../lib/mapGeometry'
import {
  compactWidgets,
  formatCompassHeading,
  formatDelayStatus,
  formatFreshness,
  formatSpeedStatus,
  formatVehicleWidgetSummary,
  inferVehicleKind,
  interpolateLatLng,
} from '../lib/vehicleTelemetry'
import type { VehicleKind } from '../lib/vehicleTelemetry'

interface Props {
  origin: Place | null
  via?: Place | null
  destination: Place | null
  userLocation: LatLng | null
  segments: Segment[]
  secondarySegments?: Segment[]
  stops: StopGroup[]
  vehicles: Vehicle[]
  /** Zmiana wartości dopasowuje widok do trasy (albo do punktów start/cel). */
  fitKey: string
  onMapClick: (lat: number, lon: number) => void
  onViewChange: (bounds: Bounds, zoom: number) => void
}

interface VehicleMotion {
  from: LatLng
  to: LatLng
  current: LatLng
  start: number
}

const PANEL_BREAKPOINT = 760 // zgodne z @media w index.css
const TILES = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const GLIDE_DURATION_MS = 1600

interface RoutePalette {
  bus: string
  busFlow: string
  tram: string
  tramFlow: string
  walk: string
  casing: string
  transferStroke: string
  transferFill: string
}

const ROUTE_COLORS_BY_DESIGN: Record<DesignVariantId, RoutePalette> = {
  v8: {
    bus: '#25527a',
    busFlow: '#bfdbfe',
    tram: '#ff5a1f',
    tramFlow: '#ffd0cc',
    walk: '#475569',
    casing: 'rgb(255 255 255 / 0.94)',
    transferStroke: '#102F46',
    transferFill: '#F7F6F1',
  },
  krem: {
    bus: '#3b2418',
    busFlow: '#f2e8da',
    tram: '#aa5a16',
    tramFlow: '#fef0dc',
    walk: '#635952',
    casing: 'rgb(250 245 238 / 0.96)',
    transferStroke: '#3b2418',
    transferFill: '#f2e8da',
  },
  szalwia: {
    bus: '#20341a',
    busFlow: '#dbe7cf',
    tram: '#269e58',
    tramFlow: '#ecfdf3',
    walk: '#4e5851',
    casing: 'rgb(247 245 239 / 0.96)',
    transferStroke: '#182315',
    transferFill: '#f7f5ef',
  },
}

function viewportPadding(wide: boolean): {
  topLeft: [number, number]
  bottomRight: [number, number]
} {
  if (!wide) {
    return {
      topLeft: [28, 84],
      bottomRight: [
        24,
        Math.round((typeof window !== 'undefined' ? window.innerHeight : 800) * 0.56),
      ],
    }
  }
  return { topLeft: [428, 68], bottomRight: [48, 48] }
}

const escapeHtml = (text: string) => text.replace(/[&<>"']/g, (char) => `&#${char.charCodeAt(0)};`)

const pin = (className: string, text: string) =>
  L.divIcon({
    className: 'map-pin-wrap',
    html: `<span class="map-pin ${className}">${escapeHtml(text)}</span>`,
    iconSize: [30, 30],
    iconAnchor: [15, 30],
  })

function vehicleGlyphSvg(kind: VehicleKind): string {
  return kind === 'tram'
    ? '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 2h6M8 2v2M4 5.5A1.5 1.5 0 0 1 5.5 4h5A1.5 1.5 0 0 1 12 5.5V11a1.5 1.5 0 0 1-1.5 1.5h-5A1.5 1.5 0 0 1 4 11zM5 12.5l-1 1.5M11 12.5l1 1.5M6 9.5h.01M10 9.5h.01"/></svg>'
    : '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3.5" y="3" width="9" height="9.5" rx="2"/><path d="M3.5 8.5h9M5.5 12.5V14M10.5 12.5V14M5.5 10.5h.01M10.5 10.5h.01"/></svg>'
}

function vehicleIcon(vehicle: Vehicle, kind: VehicleKind) {
  const delay = formatDelayStatus(vehicle.delay_seconds)
  const summary = formatVehicleWidgetSummary(vehicle)
  const heading = Math.round(vehicle.direction)
  return L.divIcon({
    className: 'map-pin-wrap',
    html: `<div class="map-vehicle-wrap"><div class="map-vehicle-widget map-vehicle-widget--${delay.tone}"><span class="map-vehicle-widget__dot" aria-hidden="true"></span><span class="map-vehicle-widget__text">${escapeHtml(summary)}</span></div><div class="map-vehicle map-vehicle--${kind} map-vehicle--${delay.tone}"><span class="map-vehicle__kind" aria-hidden="true">${vehicleGlyphSvg(kind)}</span><span class="map-vehicle__line">${escapeHtml(vehicle.line)}</span><span class="map-vehicle__arrow" aria-hidden="true" style="transform: rotate(${heading}deg)">▲</span></div></div>`,
    iconSize: [52, 28],
    iconAnchor: [26, 14],
  })
}

/** Aktualizuje widżet i kierunek w istniejącym znaczniku DOM bez jego usuwania. */
function syncVehicleElement(element: HTMLElement | undefined, vehicle: Vehicle, kind: VehicleKind) {
  if (!element) return
  const delay = formatDelayStatus(vehicle.delay_seconds)
  const widget = element.querySelector('.map-vehicle-widget')
  const widgetText = element.querySelector('.map-vehicle-widget__text')
  const pill = element.querySelector('.map-vehicle')
  const arrow = element.querySelector<HTMLElement>('.map-vehicle__arrow')
  if (widget) widget.className = `map-vehicle-widget map-vehicle-widget--${delay.tone}`
  if (widgetText) widgetText.textContent = formatVehicleWidgetSummary(vehicle)
  if (pill) pill.className = `map-vehicle map-vehicle--${kind} map-vehicle--${delay.tone}`
  if (arrow) arrow.style.transform = `rotate(${Math.round(vehicle.direction)}deg)`
}

/** Buduje bezpieczną kartę DOM z pełną telemetrią pojazdu (bez użycia innerHTML na danych API). */
function buildVehiclePopupContent(vehicle: Vehicle, kind: VehicleKind): HTMLElement {
  const delay = formatDelayStatus(vehicle.delay_seconds)
  const root = document.createElement('div')
  root.className = 'vehicle-card'

  const head = document.createElement('div')
  head.className = 'vehicle-card__head'
  const badge = document.createElement('span')
  badge.className = `line line--${kind}`
  badge.textContent = vehicle.line
  const titleWrap = document.createElement('div')
  titleWrap.className = 'vehicle-card__titles'
  const title = document.createElement('strong')
  title.className = 'vehicle-card__kind'
  title.textContent =
    kind === 'tram' ? `Tramwaj linii ${vehicle.line}` : `Autobus linii ${vehicle.line}`
  const dest = document.createElement('span')
  dest.className = 'vehicle-card__dest'
  dest.textContent = `→ ${vehicle.headsign || 'Kierunek nieznany'}`
  titleWrap.append(title, dest)
  head.append(badge, titleWrap)

  const metrics = document.createElement('dl')
  metrics.className = 'vehicle-card__metrics'
  const items: [string, string, string?][] = [
    ['Status', delay.detail, `vehicle-card__value--${delay.tone}`],
    ['Prędkość', formatSpeedStatus(vehicle.speed_kmh)],
    ['Kierunek', `${formatCompassHeading(vehicle.direction)} (${Math.round(vehicle.direction)}°)`],
    ['Odczyt', formatFreshness(vehicle.updated_at)],
  ]
  for (const [label, value, extraClass] of items) {
    const row = document.createElement('div')
    row.className = 'vehicle-card__metric'
    const dt = document.createElement('dt')
    dt.textContent = label
    const dd = document.createElement('dd')
    dd.textContent = value
    if (extraClass) dd.className = extraClass
    row.append(dt, dd)
    metrics.append(row)
  }

  root.append(head, metrics)
  return root
}

const prefersReducedMotion = () =>
  typeof window !== 'undefined' &&
  typeof window.matchMedia === 'function' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches

function currentBounds(map: L.Map): Bounds {
  const b = map.getBounds()
  return { south: b.getSouth(), west: b.getWest(), north: b.getNorth(), east: b.getEast() }
}

/** Marginesy autopanowania karty telemetrycznej dla aktualnego układu paneli. */
function vehiclePopupPadding(): {
  autoPanPaddingTopLeft: L.PointExpression
  autoPanPaddingBottomRight: L.PointExpression
} {
  const wide = typeof window !== 'undefined' && window.innerWidth >= PANEL_BREAKPOINT
  const pad = viewportPadding(wide)
  return {
    autoPanPaddingTopLeft: pad.topLeft,
    autoPanPaddingBottomRight: pad.bottomRight,
  }
}

/** Mapa Leaflet: animowana trasa, przystanki, płynnie jadące pojazdy z widżetami stanu i punkty start/cel. */
export function MapView(props: Props) {
  const design = useCurrentDesignVariant()
  const {
    origin,
    via = null,
    destination,
    userLocation,
    segments,
    secondarySegments = [],
    stops,
    vehicles,
    fitKey,
  } = props
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<L.Map | null>(null)
  const layers = useRef<Record<'secondary' | 'route' | 'stops' | 'points', L.LayerGroup> | null>(
    null,
  )
  const vehicleMarkers = useRef(new Map<number, L.Marker>())
  const vehicleMotion = useRef(new Map<number, VehicleMotion>())
  const vehicleData = useRef(new Map<number, Vehicle>())
  const vehicleLayer = useRef<L.LayerGroup | null>(null)
  const rafRef = useRef<number | null>(null)
  const segmentsRef = useRef<Segment[]>(segments)
  // Callbacki są w refie, żeby mapa nie była tworzona od nowa przy każdym renderze strony.
  const handlers = useRef({ onMapClick: props.onMapClick, onViewChange: props.onViewChange })
  useEffect(() => {
    handlers.current = { onMapClick: props.onMapClick, onViewChange: props.onViewChange }
    segmentsRef.current = segments
  })

  useEffect(() => {
    const container = containerRef.current
    if (!container) return
    const map = L.map(container, { zoomControl: false }).setView(GDANSK_CENTER, 13)
    L.control.zoom({ position: 'bottomright' }).addTo(map)
    map.attributionControl.setPrefix(false)
    L.tileLayer(TILES, { maxZoom: 19, attribution: '© OpenStreetMap' }).addTo(map)
    layers.current = {
      secondary: L.layerGroup().addTo(map),
      route: L.layerGroup().addTo(map),
      stops: L.layerGroup().addTo(map),
      points: L.layerGroup().addTo(map),
    }
    vehicleLayer.current = L.layerGroup().addTo(map)
    map.on('click', (event: L.LeafletMouseEvent) =>
      handlers.current.onMapClick(event.latlng.lat, event.latlng.lng),
    )
    const report = () => {
      const zoom = map.getZoom()
      container.classList.toggle(
        'map--compact-widgets',
        compactWidgets(zoom, vehicleMarkers.current.size),
      )
      handlers.current.onViewChange(currentBounds(map), zoom)
    }
    map.on('moveend', report)
    const observer =
      typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => map.invalidateSize())
    observer?.observe(container)
    mapRef.current = map
    report()
    const markers = vehicleMarkers.current
    const motions = vehicleMotion.current
    const dataMap = vehicleData.current
    return () => {
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current)
      observer?.disconnect()
      map.remove()
      mapRef.current = null
      markers.clear()
      motions.clear()
      dataMap.clear()
    }
  }, [])

  useEffect(() => {
    const secondary = layers.current?.secondary
    const group = layers.current?.route
    if (!group || !secondary) return
    secondary.clearLayers()
    group.clearLayers()

    if (secondarySegments.length > 0) {
      for (const seg of secondarySegments) {
        L.polyline(seg.points, {
          color: '#64748b',
          weight: seg.kind === 'walk' ? 2.5 : 4.5,
          dashArray: seg.kind === 'walk' ? '3 8' : undefined,
          opacity: 0.34,
          interactive: false,
          className: `route-dim route-dim--${seg.kind}`,
        }).addTo(secondary)
      }
    }

    const colors = ROUTE_COLORS_BY_DESIGN[design]
    for (const segment of segments) {
      const stroke =
        segment.kind === 'tram' ? colors.tram : segment.kind === 'bus' ? colors.bus : colors.walk
      L.polyline(segment.points, {
        color: segment.kind === 'walk' ? colors.casing : `${stroke}3d`,
        weight: segment.kind === 'walk' ? 8 : 12,
        opacity: segment.kind === 'walk' ? 0.78 : 0.95,
        interactive: false,
        lineCap: 'round',
        lineJoin: 'round',
        className: `route-casing route-casing--${segment.kind}`,
      }).addTo(group)

      L.polyline(segment.points, {
        color: stroke,
        weight: segment.kind === 'walk' ? 4 : 6,
        dashArray: segment.kind === 'walk' ? '3 8' : undefined,
        opacity: 0.94,
        lineCap: 'round',
        lineJoin: 'round',
        className: `route-core route-core--${segment.kind}`,
      }).addTo(group)

      L.polyline(segment.points, {
        color:
          segment.kind === 'tram'
            ? colors.tramFlow
            : segment.kind === 'bus'
              ? colors.busFlow
              : colors.walk,
        weight: 3,
        dashArray: segment.kind === 'walk' ? '3 18' : '10 22',
        opacity: 0.95,
        interactive: false,
        lineCap: 'round',
        className: `route-flow route-flow--${segment.kind}`,
      }).addTo(group)

      if (segment.kind !== 'walk' && segment.points.length >= 2) {
        const makeNode = (point: LatLng, isTransfer: boolean, stopLabel?: string) => {
          const marker = L.circleMarker(point, {
            radius: isTransfer ? 7 : 5,
            color: isTransfer ? colors.transferStroke : '#ffffff',
            weight: isTransfer ? 3 : 2.5,
            fillColor: isTransfer ? colors.transferFill : stroke,
            fillOpacity: 1,
            interactive: Boolean(stopLabel),
            className: `route-node route-node--${segment.kind}${isTransfer ? ' route-node--transfer' : ''}`,
          })
          if (stopLabel) {
            marker.bindTooltip(escapeHtml(isTransfer ? `Przesiadka: ${stopLabel}` : stopLabel), {
              direction: 'top',
            })
          }
          marker.addTo(group)
        }

        makeNode(segment.points[0], Boolean(segment.transferStart), segment.boardName)
        const endPoint = segment.points[segment.points.length - 1]
        if (endPoint) makeNode(endPoint, Boolean(segment.transferEnd), segment.alightName)
      }
    }
  }, [segments, secondarySegments, design])

  useEffect(() => {
    const group = layers.current?.points
    if (!group) return
    group.clearLayers()
    if (userLocation) {
      L.circleMarker(userLocation, {
        radius: 17,
        color: '#0b5fa5',
        weight: 1.5,
        fillColor: '#0b5fa5',
        fillOpacity: 0.16,
        interactive: false,
        className: 'map-me-pulse',
      }).addTo(group)
      L.circleMarker(userLocation, {
        radius: 8,
        color: '#ffffff',
        weight: 3,
        fillColor: '#0b5fa5',
        fillOpacity: 1,
      }).addTo(group)
    }
    if (origin && !(userLocation && origin.label === 'Moja lokalizacja')) {
      L.marker([origin.lat, origin.lon], {
        icon: pin('map-pin--from', 'A'),
        title: origin.label,
      }).addTo(group)
    }
    if (via) {
      L.marker([via.lat, via.lon], {
        icon: pin('map-pin--via', 'C'),
        title: via.label,
      }).addTo(group)
    }
    if (destination) {
      L.marker([destination.lat, destination.lon], {
        icon: pin('map-pin--to', 'B'),
        title: destination.label,
      }).addTo(group)
    }
  }, [origin, via, destination, userLocation])

  useEffect(() => {
    const group = layers.current?.stops
    if (!group) return
    group.clearLayers()
    for (const stop of stops) {
      L.circleMarker([stop.lat, stop.lon], {
        radius: 5.5,
        color: '#0b3b66',
        weight: 2,
        fillColor: '#ffffff',
        fillOpacity: 0.96,
      })
        .bindTooltip(escapeHtml(stop.name))
        .addTo(group)
    }
  }, [stops])

  // Istniejące znaczniki tylko się przesuwają (płynnie w RAF), a ich widżety stanu aktualizują się w miejscu.
  useEffect(() => {
    const group = vehicleLayer.current
    const map = mapRef.current
    if (!group) return
    const markers = vehicleMarkers.current
    const motions = vehicleMotion.current
    const dataMap = vehicleData.current
    const seen = new Set<number>()
    const now = typeof performance !== 'undefined' ? performance.now() : Date.now()
    const animate = !prefersReducedMotion()
    let needsFrame = false

    for (const vehicle of vehicles) {
      seen.add(vehicle.vehicle_id)
      dataMap.set(vehicle.vehicle_id, vehicle)
      const kind = inferVehicleKind(vehicle.line, segmentsRef.current, vehicle.kind)
      const existing = markers.get(vehicle.vehicle_id)
      if (existing) {
        syncVehicleElement(existing.getElement() ?? undefined, vehicle, kind)
        if (existing.isPopupOpen()) {
          existing.setPopupContent(buildVehiclePopupContent(vehicle, kind))
        }
        const prev = motions.get(vehicle.vehicle_id)
        const current = prev ? prev.current : ([vehicle.lat, vehicle.lon] as LatLng)
        const moved = current[0] !== vehicle.lat || current[1] !== vehicle.lon
        if (moved && animate && typeof requestAnimationFrame === 'function') {
          motions.set(vehicle.vehicle_id, {
            from: current,
            to: [vehicle.lat, vehicle.lon],
            current,
            start: now,
          })
          needsFrame = true
        } else {
          motions.set(vehicle.vehicle_id, {
            from: [vehicle.lat, vehicle.lon],
            to: [vehicle.lat, vehicle.lon],
            current: [vehicle.lat, vehicle.lon],
            start: now,
          })
          existing.setLatLng([vehicle.lat, vehicle.lon])
        }
      } else {
        const padding = vehiclePopupPadding()
        const marker = L.marker([vehicle.lat, vehicle.lon], {
          icon: vehicleIcon(vehicle, kind),
          title: `Linia ${vehicle.line} → ${vehicle.headsign}`,
          zIndexOffset: 300,
        })
          .bindPopup(
            () => {
              const latestVehicle = dataMap.get(vehicle.vehicle_id) ?? vehicle
              return buildVehiclePopupContent(
                latestVehicle,
                inferVehicleKind(latestVehicle.line, segmentsRef.current, latestVehicle.kind),
              )
            },
            {
              className: 'vehicle-popup',
              offset: [0, -34],
              maxWidth: 260,
              ...padding,
            },
          )
          .on('click', () => {
            const popup = marker.getPopup()
            if (!popup) return
            const nextPadding = vehiclePopupPadding()
            popup.options.autoPanPaddingTopLeft = nextPadding.autoPanPaddingTopLeft
            popup.options.autoPanPaddingBottomRight = nextPadding.autoPanPaddingBottomRight
          })
          .addTo(group)
        markers.set(vehicle.vehicle_id, marker)
        motions.set(vehicle.vehicle_id, {
          from: [vehicle.lat, vehicle.lon],
          to: [vehicle.lat, vehicle.lon],
          current: [vehicle.lat, vehicle.lon],
          start: now,
        })
      }
    }
    for (const [id, marker] of markers) {
      if (!seen.has(id)) {
        marker.remove()
        markers.delete(id)
        motions.delete(id)
        dataMap.delete(id)
      }
    }

    if (containerRef.current && map) {
      containerRef.current.classList.toggle(
        'map--compact-widgets',
        compactWidgets(map.getZoom(), markers.size),
      )
    }

    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current)
      rafRef.current = null
    }
    if (needsFrame && typeof requestAnimationFrame === 'function') {
      const step = (frameTime: number) => {
        let activeMotion = false
        for (const [id, motion] of motions) {
          const marker = markers.get(id)
          if (!marker) continue
          const progress = Math.min(1, (frameTime - motion.start) / GLIDE_DURATION_MS)
          if (progress < 1) activeMotion = true
          const next = interpolateLatLng(motion.from, motion.to, progress)
          motion.current = next
          marker.setLatLng(next)
        }
        rafRef.current = activeMotion ? requestAnimationFrame(step) : null
      }
      rafRef.current = requestAnimationFrame(step)
    }
  }, [vehicles, segments])

  const latest = useRef({ segments, origin, via, destination, userLocation })
  useEffect(() => {
    latest.current = { segments, origin, via, destination, userLocation }
  })
  useEffect(() => {
    const map = mapRef.current
    if (!map || !fitKey) return
    const {
      segments: segs,
      origin: from,
      via: mid,
      destination: to,
      userLocation: me,
    } = latest.current
    const points: LatLng[] = segs.flatMap((segment) => segment.points)
    if (points.length === 0) {
      if (from) points.push([from.lat, from.lon])
      if (mid) points.push([mid.lat, mid.lon])
      if (to) points.push([to.lat, to.lon])
      if (points.length === 0 && me) points.push(me)
    }
    if (points.length === 1) map.setView(points[0], Math.max(map.getZoom(), 15))
    else if (points.length > 1) {
      const wide = window.innerWidth >= PANEL_BREAKPOINT
      const pad = viewportPadding(wide)
      map.fitBounds(L.latLngBounds(points), {
        paddingTopLeft: pad.topLeft,
        paddingBottomRight: pad.bottomRight,
        maxZoom: 16,
      })
    }
  }, [fitKey])

  return <div ref={containerRef} className="map" role="application" aria-label="Mapa Gdańska" />
}
