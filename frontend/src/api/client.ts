import { getClientId } from '../lib/clientId'
import type {
  AssistantReply,
  AssistantRequest,
  AssistantStatus,
  Bounds,
  Journeys,
  NearbyStop,
  Place,
  PlaceHit,
  PlacesResult,
  RouteInput,
  Rule,
  RuleInput,
  SavedRoute,
  StopDepartures,
  StopGroup,
  Vehicle,
} from './types'

const BASE_URL: string = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1'

export interface FieldError {
  field: string
  message: string
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: FieldError[]

  constructor(status: number, code: string, message: string, details: FieldError[] = []) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

type Query = Record<string, string | number | undefined>

async function request<T>(
  path: string,
  options: { method?: string; body?: unknown; query?: Query; signal?: AbortSignal } = {},
): Promise<T> {
  const url = new URL(BASE_URL + path, window.location.origin)
  for (const [key, value] of Object.entries(options.query ?? {})) {
    if (value !== undefined) url.searchParams.set(key, String(value))
  }
  let response: Response
  try {
    response = await fetch(url, {
      method: options.method ?? 'GET',
      headers: {
        'X-Client-Id': getClientId(),
        ...(options.body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'network', 'Brak połączenia z serwerem. Sprawdź, czy API działa.')
  }
  if (response.status === 204) return undefined as T
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const error = (
      body as { error?: { code?: string; message?: string; details?: FieldError[] } } | null
    )?.error
    throw new ApiError(
      response.status,
      error?.code ?? 'unknown',
      error?.message ?? 'Nieoczekiwany błąd serwera',
      error?.details ?? [],
    )
  }
  return body as T
}

export const api = {
  listRoutes: (signal?: AbortSignal) => request<SavedRoute[]>('/routes', { signal }),
  getRoute: (id: number, signal?: AbortSignal) => request<SavedRoute>(`/routes/${id}`, { signal }),
  createRoute: (input: RouteInput) =>
    request<SavedRoute>('/routes', { method: 'POST', body: input }),
  updateRoute: (id: number, input: RouteInput) =>
    request<SavedRoute>(`/routes/${id}`, { method: 'PUT', body: input }),
  deleteRoute: (id: number) => request<void>(`/routes/${id}`, { method: 'DELETE' }),
  routeJourneys: (id: number, departAt?: string, signal?: AbortSignal) =>
    request<Journeys>(`/routes/${id}/journeys`, { query: { depart_at: departAt }, signal }),
  searchJourneys: (
    from: Place,
    to: Place,
    departAt?: string,
    signal?: AbortSignal,
    via?: Place | null,
  ) =>
    request<Journeys>('/journeys', {
      query: {
        from_lat: from.lat,
        from_lon: from.lon,
        via_lat: via?.lat,
        via_lon: via?.lon,
        to_lat: to.lat,
        to_lon: to.lon,
        depart_at: departAt,
      },
      signal,
    }),
  listRules: (routeId: number, signal?: AbortSignal) =>
    request<Rule[]>(`/routes/${routeId}/rules`, { signal }),
  createRule: (routeId: number, input: RuleInput) =>
    request<Rule>(`/routes/${routeId}/rules`, { method: 'POST', body: input }),
  updateRule: (routeId: number, ruleId: number, input: RuleInput) =>
    request<Rule>(`/routes/${routeId}/rules/${ruleId}`, { method: 'PUT', body: input }),
  deleteRule: (routeId: number, ruleId: number) =>
    request<void>(`/routes/${routeId}/rules/${ruleId}`, { method: 'DELETE' }),
  nearbyStops: (lat: number, lon: number, radius = 600, signal?: AbortSignal) =>
    request<NearbyStop[]>('/stops/nearby', { query: { lat, lon, radius }, signal }),
  stopDepartures: (stopId: number, signal?: AbortSignal) =>
    request<StopDepartures>(`/stops/${stopId}/departures`, { signal }),
  /** Pojazdy wybranych linii i/lub z widocznego obszaru mapy (trzeba podać przynajmniej jedno). */
  vehicles: (lines: string[], bounds?: Bounds, signal?: AbortSignal) =>
    request<Vehicle[]>('/vehicles', {
      query: { lines: lines.length > 0 ? lines.join(',') : undefined, ...bounds },
      signal,
    }),
  stopsInBounds: (bounds: Bounds, signal?: AbortSignal) =>
    request<StopGroup[]>('/stops/in-bounds', { query: { ...bounds }, signal }),
  searchPlaces: (q: string, signal?: AbortSignal) =>
    request<PlacesResult>('/places/search', { query: { q, limit: 8 }, signal }),
  reversePlace: (lat: number, lon: number, signal?: AbortSignal) =>
    request<PlaceHit>('/places/reverse', { query: { lat, lon }, signal }),
  assistantStatus: (signal?: AbortSignal) => request<AssistantStatus>('/assistant', { signal }),
  askAssistant: (body: AssistantRequest, signal?: AbortSignal) =>
    request<AssistantReply>('/assistant', { method: 'POST', body, signal }),
}
