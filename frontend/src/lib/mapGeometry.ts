import type { Bounds, Place, Variant } from '../api/types'

export type LatLng = [number, number]

export interface Segment {
  kind: 'walk' | 'bus' | 'tram'
  points: LatLng[]
  line?: string
  boardName?: string
  alightName?: string
  transferStart?: boolean
  transferEnd?: boolean
}

/** Domyślny widok: centrum Gdańska. */
export const GDANSK_CENTER: LatLng = [54.372, 18.612]
/** Obszar, w którym ZTM ma przystanki; poza nim lokalizacja użytkownika nie przesuwa mapy. */
export const SERVICE_AREA: Bounds = { south: 54.25, west: 18.35, north: 54.55, east: 18.95 }
/** Przystanki rysujemy dopiero po przybliżeniu, żeby nie zasłaniały mapy. */
export const STOPS_MIN_ZOOM = 15

export function inServiceArea(lat: number, lon: number): boolean {
  const a = SERVICE_AREA
  return lat >= a.south && lat <= a.north && lon >= a.west && lon <= a.east
}

/**
 * Odcinki wariantu do narysowania. Dojście pieszo ma `path` (po ulicach), a gdy go brak, łączymy sąsiednie punkty: start → pierwsze wsiadanie, wysiadanie → wsiadanie (przesiadka), wysiadanie → cel.
 */
export function variantSegments(variant: Variant, origin: Place, destination: Place): Segment[] {
  const segments: Segment[] = []
  let cursor: LatLng = [origin.lat, origin.lon]
  const rideIndexes = variant.legs
    .map((leg, i) => (leg.type === 'ride' ? i : -1))
    .filter((i) => i >= 0)
  const firstRideIdx = rideIndexes[0] ?? -1
  const lastRideIdx = rideIndexes[rideIndexes.length - 1] ?? -1

  variant.legs.forEach((leg, index) => {
    if (leg.type === 'ride') {
      const board: LatLng = [leg.board.lat, leg.board.lon]
      const alight: LatLng = [leg.alight.lat, leg.alight.lon]
      const shape = (leg.shape ?? []).map(([lat, lon]): LatLng => [lat, lon])
      const path = shape.length >= 2 ? shape : leg.path.map((stop): LatLng => [stop.lat, stop.lon])
      segments.push({
        kind: leg.kind,
        line: leg.line,
        boardName: leg.board.name,
        alightName: leg.alight.name,
        transferStart: index !== firstRideIdx,
        transferEnd: index !== lastRideIdx,
        points: path.length >= 2 ? path : [board, alight],
      })
      cursor = alight
      return
    }
    const next = variant.legs.slice(index + 1).find((candidate) => candidate.type === 'ride')
    const target: LatLng = next
      ? [next.board.lat, next.board.lon]
      : [destination.lat, destination.lon]
    const walkPath = (leg.path ?? []).map(([lat, lon]): LatLng => [lat, lon])
    segments.push({ kind: 'walk', points: walkPath.length >= 2 ? walkPath : [cursor, target] })
    cursor = target
  })
  return segments
}

/** Numery linii z wariantu (bez powtórzeń), do filtrowania pozycji pojazdów. */
export function variantLines(variant: Variant | null): string[] {
  if (!variant) return []
  const lines = variant.legs.flatMap((leg) => (leg.type === 'ride' ? [leg.line] : []))
  return [...new Set(lines)].slice(0, 10)
}

export function segmentsBounds(segments: Segment[], extra: LatLng[] = []): LatLng[] {
  return [...segments.flatMap((segment) => segment.points), ...extra]
}

export function sameBounds(a: Bounds | null, b: Bounds | null): boolean {
  if (!a || !b) return a === b
  return a.south === b.south && a.west === b.west && a.north === b.north && a.east === b.east
}
