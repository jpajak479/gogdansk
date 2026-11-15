import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiError, journeys, mockFetch, place, ROUTE } from '../test/api'
import { ApiError, api } from './client'

afterEach(() => vi.unstubAllGlobals())

describe('api client', () => {
  it('sends the client id and query parameters, skipping undefined ones', async () => {
    const mock = mockFetch(() => ({ body: journeys() }))

    await api.searchJourneys(place('A', 54.1, 18.1), place('B', 54.2, 18.2), undefined)

    const [url, init] = mock.mock.calls[0] as [string, RequestInit]
    const parsed = new URL(String(url))
    expect(parsed.pathname).toBe('/api/v1/journeys')
    expect(parsed.searchParams.get('from_lat')).toBe('54.1')
    expect(parsed.searchParams.has('depart_at')).toBe(false)
    expect((init.headers as Record<string, string>)['X-Client-Id']).toMatch(/^[0-9a-f-]{36}$/)
  })

  it('posts JSON bodies', async () => {
    const mock = mockFetch(() => ({ status: 201, body: ROUTE }))

    await api.createRoute({
      name: ROUTE.name,
      origin: ROUTE.origin,
      destination: ROUTE.destination,
    })

    const init = mock.mock.calls[0][1] as RequestInit
    expect(init.method).toBe('POST')
    expect((init.headers as Record<string, string>)['Content-Type']).toBe('application/json')
    expect(JSON.parse(String(init.body)).name).toBe(ROUTE.name)
  })

  it('returns nothing for 204 responses', async () => {
    mockFetch(() => ({ status: 204 }))

    await expect(api.deleteRoute(1)).resolves.toBeUndefined()
  })

  it('turns API errors into ApiError with code and message', async () => {
    mockFetch(() => apiError(404, 'route_not_found', 'Nie ma takiej trasy'))

    const error = await api.getRoute(9).catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      status: 404,
      code: 'route_not_found',
      message: 'Nie ma takiej trasy',
    })
  })

  it('keeps validation details', async () => {
    mockFetch(() => ({
      status: 422,
      body: {
        error: {
          code: 'validation_error',
          message: 'Źle',
          details: [{ field: 'name', message: 'x' }],
        },
      },
    }))

    const error = (await api.listRoutes().catch((e: unknown) => e)) as ApiError

    expect(error.details).toEqual([{ field: 'name', message: 'x' }])
  })

  it('uses a generic message when the error body is not JSON', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response('<html>', { status: 502 })),
    )

    const error = (await api.listRoutes().catch((e: unknown) => e)) as ApiError

    expect(error).toMatchObject({
      status: 502,
      code: 'unknown',
      message: 'Nieoczekiwany błąd serwera',
    })
  })

  it('reports a network failure in plain Polish', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Promise.reject(new TypeError('Failed to fetch'))),
    )

    const error = (await api.listRoutes().catch((e: unknown) => e)) as ApiError

    expect(error).toMatchObject({ status: 0, code: 'network' })
    expect(error.message).toContain('Brak połączenia')
  })

  it('lets aborts through untouched', async () => {
    const abort = new DOMException('Aborted', 'AbortError')
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Promise.reject(abort)),
    )

    await expect(api.listRoutes()).rejects.toBe(abort)
  })

  it('calls the remaining endpoints with the expected paths', async () => {
    const mock = mockFetch(() => ({ body: [] }))

    await api.searchPlaces('wrz')
    await api.routeJourneys(3, '2026-11-13T10:00')
    await api.updateRoute(3, { name: 'n', origin: ROUTE.origin, destination: ROUTE.destination })

    const paths = mock.mock.calls.map(([url]) => new URL(String(url)).pathname)
    expect(paths).toEqual([
      '/api/v1/places/search',
      '/api/v1/routes/3/journeys',
      '/api/v1/routes/3',
    ])
    expect(mock.mock.calls[2][1]?.method).toBe('PUT')
  })
})

describe('rules, nearby stops and vehicles', () => {
  it('calls the rule endpoints with the right methods and bodies', async () => {
    const mock = mockFetch(() => ({ body: [] }))
    const rule = {
      kind: 'penalty' as const,
      line: '122',
      minutes: 10,
      from_time: null,
      to_time: null,
      days: [],
      note: '',
    }

    await api.listRules(3)
    await api.createRule(3, rule)
    await api.updateRule(3, 9, rule)
    await api.deleteRule(3, 9)

    const calls = mock.mock.calls.map(([url, init]) => [
      new URL(String(url)).pathname,
      (init as RequestInit).method,
    ])
    expect(calls).toEqual([
      ['/api/v1/routes/3/rules', 'GET'],
      ['/api/v1/routes/3/rules', 'POST'],
      ['/api/v1/routes/3/rules/9', 'PUT'],
      ['/api/v1/routes/3/rules/9', 'DELETE'],
    ])
    expect(JSON.parse(String((mock.mock.calls[1][1] as RequestInit).body)).line).toBe('122')
  })

  it('passes coordinates, radius and the list of lines as query parameters', async () => {
    const mock = mockFetch(() => ({ body: [] }))

    await api.nearbyStops(54.35, 18.64, 300)
    await api.stopDepartures(116)
    await api.vehicles(['122', '6'])
    await api.vehicles([], { south: 54.3, west: 18.5, north: 54.4, east: 18.7 })
    await api.stopsInBounds({ south: 54.3, west: 18.5, north: 54.4, east: 18.7 })
    await api.reversePlace(54.35, 18.64)

    const urls = mock.mock.calls.map(([url]) => new URL(String(url)))
    expect(urls[0].searchParams.get('radius')).toBe('300')
    expect(urls[0].searchParams.get('lat')).toBe('54.35')
    expect(urls[1].pathname).toBe('/api/v1/stops/116/departures')
    expect(urls[2].searchParams.get('lines')).toBe('122,6')
    expect(urls[2].searchParams.has('south')).toBe(false)
    expect(urls[3].searchParams.has('lines')).toBe(false) // sam obszar mapy, bez filtra linii
    expect(urls[3].searchParams.get('west')).toBe('18.5')
    expect(urls[4].pathname).toBe('/api/v1/stops/in-bounds')
    expect(urls[5].pathname).toBe('/api/v1/places/reverse')
  })
})

describe('api client with a relative API address', () => {
  it('resolves it against the page origin instead of throwing', async () => {
    vi.resetModules()
    vi.stubEnv('VITE_API_URL', '/api/v1')
    const mock = mockFetch(() => ({ body: [] }))
    const { api: relativeApi } = await import('./client')

    await relativeApi.listRoutes()

    expect(String(mock.mock.calls[0][0])).toBe(`${window.location.origin}/api/v1/routes`)
    vi.unstubAllEnvs()
    vi.resetModules()
  })
})
