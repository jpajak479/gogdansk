import { vi } from 'vitest'
import type { Journeys, SavedRoute, Variant } from '../api/types'

export interface MockReply {
  status?: number
  body?: unknown
}

export type MockHandler = (url: URL, init: RequestInit) => MockReply | Promise<MockReply>

/** Podmienia `fetch` obsługą testową; zwraca mock, żeby sprawdzać wywołania. */
export function mockFetch(handler: MockHandler) {
  const mock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = new URL(String(input))
    const reply = await handler(url, init)
    const status = reply.status ?? 200
    return new Response(status === 204 ? null : JSON.stringify(reply.body ?? null), { status })
  })
  vi.stubGlobal('fetch', mock)
  return mock
}

export const place = (label: string, lat: number, lon: number) => ({ label, lat, lon })

export const ROUTE: SavedRoute = {
  id: 1,
  name: 'Dom → Politechnika',
  origin: place('Wrzeszcz PKP', 54.38, 18.6),
  destination: place('Politechnika', 54.37, 18.61),
  created_at: '2026-11-13T09:00:00+01:00',
  updated_at: '2026-11-13T09:00:00+01:00',
}

const stop = (id: number, name: string) => ({ id, name, lat: 54.3, lon: 18.6 })

export function variant(overrides: Partial<Variant> = {}): Variant {
  return {
    leave_at: '2026-11-13T07:42:00+01:00',
    arrive_at: '2026-11-13T08:21:00+01:00',
    duration_minutes: 39,
    transfers: 0,
    walk_minutes: 4,
    labels: ['earliest_arrival'],
    notes: [],
    explanation: [],
    source: 'scheduled',
    legs: [
      {
        type: 'walk',
        from_name: null,
        to_name: 'Wrzeszcz PKP 05',
        minutes: 4,
        seconds: 230,
        estimated: true,
      },
      {
        type: 'ride',
        line: '6',
        route_id: '6',
        kind: 'tram',
        headsign: 'Łostowice',
        board: stop(1, 'Wrzeszcz PKP 05'),
        alight: stop(2, 'Politechnika 01'),
        departs_at: '2026-11-13T07:46:00+01:00',
        arrives_at: '2026-11-13T08:21:00+01:00',
        source: 'scheduled',
        arrival_source: 'scheduled',
        delay_seconds: null,
        transfer_at_risk: false,
        transfer_missed: false,
        rule_minutes: 0,
        path: [],
        trip_id: 't1',
        service_date: '20261113',
      },
    ],
    ...overrides,
  }
}

export function journeys(
  variants: Variant[] = [variant()],
  overrides: Partial<Journeys> = {},
): Journeys {
  return {
    depart_at: '2026-11-13T07:35:00+01:00',
    window_minutes: 45,
    live: false,
    live_note: 'Czasy rozkładowe (dane na żywo wyłączone lub niedostępne).',
    rules_applied: 0,
    rules_note: null,
    origin_stops: 3,
    destination_stops: 2,
    walk_only_minutes: null,
    variants,
    ...overrides,
  }
}

export function apiError(status: number, code: string, message: string): MockReply {
  return { status, body: { error: { code, message } } }
}

type Reply = MockReply | ((url: URL, init: RequestInit) => MockReply | Promise<MockReply>)

/** Mock API po kluczach „METODA /ścieżka” (bez prefiksu /api/v1); nieobsłużone żądanie psuje test. */
export function mockRoutes(routes: Record<string, Reply>) {
  return mockFetch((url, init) => {
    const key = `${init.method ?? 'GET'} ${url.pathname.replace('/api/v1', '')}`
    const reply = routes[key]
    if (!reply) throw new Error(`Nieobsłużone żądanie: ${key}`)
    return typeof reply === 'function' ? reply(url, init) : reply
  })
}

export const PLACES = {
  places: [
    { label: 'Wrzeszcz PKP', subtitle: 'Przystanek ZTM', lat: 54.381, lon: 18.604, kind: 'stop' },
    { label: 'Politechnika', subtitle: 'Przystanek ZTM', lat: 54.37, lon: 18.61, kind: 'stop' },
    {
      label: 'Galeria Bałtycka',
      subtitle: 'Aleja Grunwaldzka, Wrzeszcz Górny',
      lat: 54.3826,
      lon: 18.6007,
      kind: 'place',
    },
  ],
  geocoder_available: true,
}
