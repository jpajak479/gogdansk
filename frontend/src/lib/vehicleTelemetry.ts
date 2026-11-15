import type { Vehicle } from '../api/types'
import type { LatLng, Segment } from './mapGeometry'

export type VehicleKind = 'bus' | 'tram'

export interface DelayStatus {
  tone: 'ontime' | 'delayed' | 'early'
  short: string
  detail: string
}

/**
 * Tramwaj czy autobus: najpierw rodzaj podany przez API (z rozkładu), potem z aktywnego wariantu,
 * a dopiero na końcu zgadywany z numeracji ZTM Gdańsk (linie 1–19 to tramwaje).
 */
export function inferVehicleKind(
  line: string,
  segments: Segment[],
  known?: VehicleKind | null,
): VehicleKind {
  if (known) return known
  const matched = segments.find((segment) => segment.line === line && segment.kind !== 'walk')
  if (matched) return matched.kind === 'tram' ? 'tram' : 'bus'
  const num = Number(line)
  if (/^\d{1,2}$/.test(line.trim()) && Number.isFinite(num) && num >= 1 && num <= 19) {
    return 'tram'
  }
  return 'bus'
}

/** Zwraca zwięzły status opóźnienia do widżetu nad pojazdem i karty szczegółów. */
export function formatDelayStatus(delaySeconds: number): DelayStatus {
  const minutes = Math.round(delaySeconds / 60)
  if (Math.abs(delaySeconds) < 30 || minutes === 0) {
    return { tone: 'ontime', short: 'OK', detail: 'Na czas' }
  }
  if (minutes > 0) {
    return {
      tone: 'delayed',
      short: `+${minutes}m`,
      detail: `Opóźniony +${minutes} min`,
    }
  }
  return {
    tone: 'early',
    short: `${minutes}m`,
    detail: `Przed czasem ${minutes} min`,
  }
}

export function formatSpeedStatus(speedKmh: number): string {
  const rounded = Math.round(speedKmh)
  return rounded >= 3 ? `${rounded} km/h` : 'Postój'
}

export function formatCompassHeading(degrees: number): string {
  const dirs = ['Pn', 'Pn-Wsch', 'Wsch', 'Pd-Wsch', 'Pd', 'Pd-Zach', 'Zach', 'Pn-Zach']
  const normalized = ((degrees % 360) + 360) % 360
  return dirs[Math.round(normalized / 45) % 8]
}

export function formatFreshness(updatedAt: string, nowMs = Date.now()): string {
  const parsed = Date.parse(updatedAt)
  if (!Number.isFinite(parsed)) return 'na żywo'
  const diffS = Math.max(0, Math.round((nowMs - parsed) / 1000))
  if (diffS < 15) return 'przed chwilą'
  if (diffS < 60) return `${diffS} s temu`
  const diffMin = Math.round(diffS / 60)
  return `${diffMin} min temu`
}

export function formatVehicleWidgetSummary(vehicle: Vehicle): string {
  const delay = formatDelayStatus(vehicle.delay_seconds)
  const delayChip = delay.tone === 'ontime' ? 'o czasie' : delay.short
  return `${delayChip} · ${formatSpeedStatus(vehicle.speed_kmh)}`
}

/** Dymki nad pojazdami pokazujemy dopiero po przybliżeniu i gdy pojazdów jest niewiele; inaczej zasłaniają mapę. */
export const DETAIL_WIDGET_ZOOM = 14
export const DENSE_VEHICLES_LIMIT = 24

export function compactWidgets(zoom: number, vehicleCount: number): boolean {
  return zoom < DETAIL_WIDGET_ZOOM || vehicleCount > DENSE_VEHICLES_LIMIT
}

export function easeOutCubic(t: number): number {
  const clamped = Math.max(0, Math.min(1, t))
  return 1 - (1 - clamped) ** 3
}

export function interpolateLatLng(from: LatLng, to: LatLng, progress: number): LatLng {
  const t = easeOutCubic(progress)
  return [from[0] + (to[0] - from[0]) * t, from[1] + (to[1] - from[1]) * t]
}
