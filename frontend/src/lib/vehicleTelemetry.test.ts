import { describe, expect, it } from 'vitest'
import type { Vehicle } from '../api/types'
import {
  compactWidgets,
  formatCompassHeading,
  formatDelayStatus,
  formatFreshness,
  formatSpeedStatus,
  formatVehicleWidgetSummary,
  inferVehicleKind,
  interpolateLatLng,
} from './vehicleTelemetry'

const vehicle = (overrides: Partial<Vehicle> = {}): Vehicle => ({
  vehicle_id: 1,
  line: '6',
  headsign: 'Łostowice',
  lat: 54.36,
  lon: 18.62,
  delay_seconds: 0,
  speed_kmh: 28,
  direction: 90,
  updated_at: '2026-11-13T21:00:00Z',
  ...overrides,
})

describe('vehicleTelemetry', () => {
  it('infers bus vs tram from segments first and falls back to ZTM line numbering', () => {
    expect(inferVehicleKind('6', [{ kind: 'bus', line: '6', points: [] }])).toBe('bus')
    expect(inferVehicleKind('12', [])).toBe('tram')
    expect(inferVehicleKind('122', [])).toBe('bus')
    expect(inferVehicleKind('N1', [])).toBe('bus')
  })

  it('trusts the kind from the API before segments and numbering', () => {
    expect(inferVehicleKind('12', [], 'bus')).toBe('bus') // np. autobus zastępczy za tramwaj
    expect(inferVehicleKind('122', [{ kind: 'bus', line: '122', points: [] }], 'tram')).toBe('tram')
    expect(inferVehicleKind('12', [], null)).toBe('tram') // API nie wie: zostaje heurystyka
  })

  it('shows vehicle widgets only when zoomed in and the map is not crowded', () => {
    expect(compactWidgets(13, 5)).toBe(true)
    expect(compactWidgets(14, 5)).toBe(false)
    expect(compactWidgets(16, 25)).toBe(true)
    expect(compactWidgets(16, 24)).toBe(false)
  })

  it('formats delay badges and speed status without relying on color alone', () => {
    expect(formatDelayStatus(15)).toEqual({ tone: 'ontime', short: 'OK', detail: 'Na czas' })
    expect(formatDelayStatus(180)).toEqual({
      tone: 'delayed',
      short: '+3m',
      detail: 'Opóźniony +3 min',
    })
    expect(formatDelayStatus(-120)).toEqual({
      tone: 'early',
      short: '-2m',
      detail: 'Przed czasem -2 min',
    })
    expect(formatSpeedStatus(2)).toBe('Postój')
    expect(formatSpeedStatus(34.6)).toBe('35 km/h')
  })

  it('builds readable widget summary, compass heading and sample freshness', () => {
    expect(formatVehicleWidgetSummary(vehicle())).toBe('o czasie · 28 km/h')
    expect(formatVehicleWidgetSummary(vehicle({ delay_seconds: 240, speed_kmh: 0 }))).toBe(
      '+4m · Postój',
    )
    expect(formatCompassHeading(0)).toBe('Pn')
    expect(formatCompassHeading(135)).toBe('Pd-Wsch')
    expect(formatCompassHeading(-45)).toBe('Pn-Zach')

    const base = Date.parse('2026-11-13T21:00:00Z')
    expect(formatFreshness('2026-11-13T21:00:00Z', base + 8_000)).toBe('przed chwilą')
    expect(formatFreshness('2026-11-13T21:00:00Z', base + 27_000)).toBe('27 s temu')
    expect(formatFreshness('2026-11-13T21:00:00Z', base + 120_000)).toBe('2 min temu')
    expect(formatFreshness('niepoprawna-data', base)).toBe('na żywo')
  })

  it('interpolates coordinates smoothly with clamping at endpoints', () => {
    expect(interpolateLatLng([54.3, 18.6], [54.4, 18.7], 0)).toEqual([54.3, 18.6])
    expect(interpolateLatLng([54.3, 18.6], [54.4, 18.7], 1)).toEqual([54.4, 18.7])
    expect(interpolateLatLng([54.3, 18.6], [54.4, 18.7], 2)).toEqual([54.4, 18.7])
    const mid = interpolateLatLng([54.3, 18.6], [54.4, 18.7], 0.5)
    expect(mid[0]).toBeGreaterThan(54.35)
    expect(mid[0]).toBeLessThan(54.4)
  })
})
