import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ComponentProps } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { BrandMarkLink, MainNav } from '../components/BrandBar'
import type { MapView } from '../components/MapView'
import { apiError, journeys, mockRoutes, PLACES, ROUTE, variant } from '../test/api'
import { MapPage } from './MapPage'

type MapProps = ComponentProps<typeof MapView>

const map = vi.hoisted(() => ({ props: null as unknown }))
const mapProps = () => map.props as MapProps

vi.mock('../components/MapView', () => ({
  MapView: (props: MapProps) => {
    map.props = props
    return (
      <div>
        <button type="button" onClick={() => props.onMapClick(54.4, 18.5)}>
          Kliknij mapę
        </button>
        <button
          type="button"
          onClick={() =>
            props.onViewChange({ south: 54.3, west: 18.5, north: 54.4, east: 18.7 }, 16)
          }
        >
          Zmień widok
        </button>
      </div>
    )
  },
}))

const HERE = { latitude: 54.35, longitude: 18.64 }

function stubLocation(result: 'ok' | 'denied' | 'none', position = HERE) {
  if (result === 'none') {
    vi.stubGlobal('navigator', {})
    return
  }
  const getCurrentPosition = vi.fn((success: PositionCallback, fail: PositionErrorCallback) => {
    if (result === 'ok') success({ coords: position } as GeolocationPosition)
    else fail({} as GeolocationPositionError)
  })
  vi.stubGlobal('navigator', { geolocation: { getCurrentPosition } })
  return getCurrentPosition
}

const calls = (mock: ReturnType<typeof mockRoutes>, suffix: string) =>
  mock.mock.calls.filter(([url]) => new URL(String(url)).pathname.endsWith(suffix))

async function chooseDestination(query: string, option: RegExp) {
  await userEvent.type(screen.getByRole('combobox', { name: 'Dokąd' }), query)
  await userEvent.click(await screen.findByRole('option', { name: option }))
}

const api = {
  'GET /places/search': { body: PLACES },
  'GET /journeys': { body: journeys() },
  'GET /vehicles': { body: [] },
  'GET /stops/in-bounds': { body: [] },
  'GET /stops/nearby': { body: [] },
}

beforeEach(() => {
  map.props = null
})
afterEach(() => vi.unstubAllGlobals())

describe('MapPage: start from my location', () => {
  it('fills "Skąd" with the browser location and shows it on the map', async () => {
    stubLocation('ok')

    render(<MapPage navigate={vi.fn()} />)

    expect(await screen.findByDisplayValue('Moja lokalizacja')).toBeInTheDocument()
    expect(mapProps().userLocation).toEqual([54.35, 18.64])
    expect(mapProps().origin).toEqual({ label: 'Moja lokalizacja', lat: 54.35, lon: 18.64 })
  })

  it('stays usable when the location is denied or unavailable', async () => {
    const denied = stubLocation('denied')
    const { unmount } = render(<MapPage navigate={vi.fn()} />)

    expect(screen.getByRole('combobox', { name: 'Skąd' })).toHaveValue('')
    expect(screen.queryByRole('alert')).toBeNull()
    expect(denied).toHaveBeenCalledTimes(1)
    unmount()

    stubLocation('none')
    render(<MapPage navigate={vi.fn()} />)
    expect(screen.getByRole('combobox', { name: 'Skąd' })).toHaveValue('')
  })

  it('does not use a location outside the ZTM area as the start and does not move the map', async () => {
    stubLocation('ok', { latitude: 52.2, longitude: 21.0 })
    const mock = mockRoutes(api)

    render(<MapPage navigate={vi.fn()} />)

    expect(await screen.findByText(/poza obszarem ZTM Gdańsk/)).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Skąd' })).toHaveValue('')
    expect(mapProps().origin).toBeNull()
    expect(mapProps().fitKey).toBe('') // brak punktów do pokazania: mapa zostaje nad Gdańskiem
    expect(screen.queryByRole('region', { name: 'Przystanki w pobliżu' })).toBeNull()
    expect(calls(mock, '/stops/nearby')).toHaveLength(0)
  })

  it('ignores the location button outside the ZTM area as well', async () => {
    stubLocation('denied')
    render(<MapPage navigate={vi.fn()} />)
    stubLocation('ok', { latitude: 52.2, longitude: 21.0 })

    await userEvent.click(screen.getByRole('button', { name: 'Użyj mojej lokalizacji' }))

    expect(await screen.findByText(/poza obszarem ZTM Gdańsk/)).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Skąd' })).toHaveValue('')
  })

  it('shows nearby stops until a destination is chosen', async () => {
    stubLocation('ok')
    const stop = {
      id: 1,
      name: 'Dworzec Główny 01',
      lat: 54.356,
      lon: 18.643,
      distance_m: 80,
      walk_seconds: 70,
      walk_minutes: 1,
      lines: ['6'],
      departures: [],
    }
    mockRoutes({ ...api, 'GET /stops/nearby': { body: [stop] } })
    render(<MapPage navigate={vi.fn()} />)

    expect(await screen.findByText('Dworzec Główny 01')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Przystanki w pobliżu' })).toBeInTheDocument()

    await chooseDestination('pol', /Politechnika/)

    await waitFor(() =>
      expect(screen.queryByRole('region', { name: 'Przystanki w pobliżu' })).toBeNull(),
    )
  })

  it('can ask for the location again with the button', async () => {
    stubLocation('denied')
    render(<MapPage navigate={vi.fn()} />)
    stubLocation('ok')

    await userEvent.click(screen.getByRole('button', { name: 'Użyj mojej lokalizacji' }))

    expect(await screen.findByDisplayValue('Moja lokalizacja')).toBeInTheDocument()
  })
})

describe('MapPage: searching a route', () => {
  it('searches automatically from my location to a place that is not a stop', async () => {
    stubLocation('ok')
    const mock = mockRoutes(api)
    render(<MapPage navigate={vi.fn()} />)
    await screen.findByDisplayValue('Moja lokalizacja')

    await chooseDestination('gale', /Galeria Bałtycka/)

    expect(await screen.findByRole('region', { name: 'Kiedy wyjść' })).toBeInTheDocument()
    const query = new URL(String(calls(mock, '/journeys')[0][0])).searchParams
    expect(query.get('from_lat')).toBe('54.35')
    expect(query.get('to_lat')).toBe('54.3826')
    expect(query.get('to_lon')).toBe('18.6007')
  })

  it('draws the chosen variant on the map and switches when another one is picked', async () => {
    stubLocation('ok')
    const second = variant({ leave_at: '2026-11-13T07:55:00+01:00', labels: ['leave_later'] })
    mockRoutes({ ...api, 'GET /journeys': { body: journeys([variant(), second]) } })
    render(<MapPage navigate={vi.fn()} />)
    await screen.findByDisplayValue('Moja lokalizacja')
    await chooseDestination('pol', /Politechnika/)
    await screen.findByRole('region', { name: 'Kiedy wyjść' })

    expect(mapProps().segments.map((segment) => segment.kind)).toEqual(['walk', 'tram'])
    expect(document.querySelectorAll('.variant--selected')).toHaveLength(1)

    await userEvent.click(screen.getByRole('button', { name: /07:55/ }))

    await waitFor(() =>
      expect(document.querySelector('.variant--selected')).toHaveTextContent('07:55'),
    )
  })

  it('does not search for the same start and destination', async () => {
    stubLocation('denied')
    const mock = mockRoutes(api)
    render(<MapPage navigate={vi.fn()} />)

    await userEvent.type(screen.getByRole('combobox', { name: 'Skąd' }), 'wrz')
    await userEvent.click(await screen.findByRole('option', { name: /Wrzeszcz PKP/ }))
    await chooseDestination('wrz', /Wrzeszcz PKP/)

    expect(screen.getByText(/różnymi miejscami/)).toBeInTheDocument()
    expect(calls(mock, '/journeys')).toHaveLength(0)
  })

  it('supports adding, searching through, saving, and removing an intermediate via point ("Przez")', async () => {
    stubLocation('ok')
    const navigate = vi.fn()
    const mock = mockRoutes({
      ...api,
      'GET /places/reverse': apiError(404, 'place_not_found', 'Brak'),
      'POST /routes': { status: 201, body: { ...ROUTE, id: 12 } },
    })
    render(<MapPage navigate={navigate} />)
    await screen.findByDisplayValue('Moja lokalizacja')
    await chooseDestination('gale', /Galeria Bałtycka/)
    await screen.findByRole('region', { name: 'Kiedy wyjść' })

    await userEvent.click(screen.getByRole('button', { name: /Dodaj punkt pośredni/ }))
    await userEvent.type(screen.getByRole('combobox', { name: 'Przez' }), 'wrz')
    await userEvent.click(await screen.findByRole('option', { name: /Wrzeszcz PKP/ }))

    await waitFor(() => {
      const latest = new URL(String(calls(mock, '/journeys').at(-1)?.[0])).searchParams
      expect(latest.get('via_lat')).toBe('54.381')
      expect(latest.get('via_lon')).toBe('18.604')
    })
    expect(mapProps().via).toEqual({ label: 'Wrzeszcz PKP', lat: 54.381, lon: 18.604 })

    await userEvent.click(await screen.findByRole('button', { name: 'Zapisz jako moją trasę' }))
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/trasy/12'))
    const post = mock.mock.calls.find(([, init]) => init?.method === 'POST')
    const body = JSON.parse(String(post?.[1]?.body))
    expect(body.name).toBe('Moja lokalizacja → Wrzeszcz PKP → Galeria Bałtycka')
    expect(body.via).toEqual({ label: 'Wrzeszcz PKP', lat: 54.381, lon: 18.604 })

    await userEvent.click(screen.getByRole('button', { name: 'Usuń punkt pośredni' }))
    expect(screen.queryByRole('combobox', { name: 'Przez' })).toBeNull()
    expect(mapProps().via).toBeNull()
  })

  it('reports an error when the intermediate via point equals the start or destination', async () => {
    stubLocation('denied')
    const mock = mockRoutes(api)
    render(<MapPage navigate={vi.fn()} />)

    await userEvent.type(screen.getByRole('combobox', { name: 'Skąd' }), 'wrz')
    await userEvent.click(await screen.findByRole('option', { name: /Wrzeszcz PKP/ }))
    await chooseDestination('pol', /Politechnika/)
    await screen.findByRole('region', { name: 'Kiedy wyjść' })
    const initialCalls = calls(mock, '/journeys').length

    await userEvent.click(screen.getByRole('button', { name: /Dodaj punkt pośredni/ }))
    await userEvent.type(screen.getByRole('combobox', { name: 'Przez' }), 'wrz')
    await userEvent.click(await screen.findByRole('option', { name: /Wrzeszcz PKP/ }))

    expect(screen.getByText(/Punkt pośredni musi różnić się/)).toBeInTheDocument()
    expect(calls(mock, '/journeys')).toHaveLength(initialCalls)
  })

  it('reports errors and retries the same search', async () => {
    stubLocation('ok')
    let attempts = 0
    mockRoutes({
      ...api,
      'GET /journeys': () =>
        ++attempts === 1
          ? apiError(422, 'no_stops_near_origin', 'Brak przystanków')
          : { body: journeys() },
    })
    render(<MapPage navigate={vi.fn()} />)
    await screen.findByDisplayValue('Moja lokalizacja')
    await chooseDestination('pol', /Politechnika/)

    await userEvent.click(await screen.findByRole('button', { name: 'Spróbuj ponownie' }))

    expect(await screen.findByRole('region', { name: 'Kiedy wyjść' })).toBeInTheDocument()
  })

  it('searches again when the time changes', async () => {
    stubLocation('ok')
    const mock = mockRoutes(api)
    render(<MapPage navigate={vi.fn()} />)
    await screen.findByDisplayValue('Moja lokalizacja')
    await chooseDestination('pol', /Politechnika/)
    await screen.findByRole('region', { name: 'Kiedy wyjść' })

    await userEvent.click(screen.getByRole('radio', { name: 'Za 15 min' }))

    await waitFor(() => expect(calls(mock, '/journeys')).toHaveLength(2))
    expect(
      new URL(String(calls(mock, '/journeys')[1][0])).searchParams.get('depart_at'),
    ).toBeTruthy()
  })

  it('swaps start and destination', async () => {
    stubLocation('ok')
    mockRoutes(api)
    render(<MapPage navigate={vi.fn()} />)
    await screen.findByDisplayValue('Moja lokalizacja')
    await chooseDestination('pol', /Politechnika/)

    await userEvent.click(screen.getByRole('button', { name: 'Zamień miejscami' }))

    expect(screen.getByRole('combobox', { name: 'Skąd' })).toHaveValue('Politechnika')
    expect(screen.getByRole('combobox', { name: 'Dokąd' })).toHaveValue('Moja lokalizacja')
  })

  it('invites to pick a destination before one is chosen', () => {
    stubLocation('none')
    render(<MapPage navigate={vi.fn()} />)

    expect(screen.getByText(/Wybierz cel/)).toBeInTheDocument()
  })
})

describe('MapPage: picking points on the map', () => {
  it('sets the destination from a map click and names it with reverse geocoding', async () => {
    stubLocation('ok')
    const mock = mockRoutes({
      ...api,
      'GET /places/reverse': {
        body: { label: 'Długa 1', subtitle: '', lat: 54.4, lon: 18.5, kind: 'address' },
      },
    })
    render(<MapPage navigate={vi.fn()} />)
    await screen.findByDisplayValue('Moja lokalizacja')

    await userEvent.click(screen.getByRole('button', { name: 'Kliknij mapę' }))

    expect(await screen.findByDisplayValue('Długa 1')).toBeInTheDocument()
    expect(await screen.findByRole('region', { name: 'Kiedy wyjść' })).toBeInTheDocument()
    const query = new URL(String(calls(mock, '/journeys').at(-1)?.[0])).searchParams
    expect(query.get('to_lat')).toBe('54.4')
  })

  it('keeps a neutral name when the place has no name', async () => {
    stubLocation('denied')
    mockRoutes({ ...api, 'GET /places/reverse': apiError(404, 'place_not_found', 'Brak') })
    render(<MapPage navigate={vi.fn()} />)

    await userEvent.click(screen.getByRole('button', { name: 'Kliknij mapę' }))

    expect(await screen.findByDisplayValue('Wybrany punkt na mapie')).toBeInTheDocument()
  })

  it('uses the click as the start when the destination is already chosen but the start is missing', async () => {
    stubLocation('denied')
    mockRoutes({ ...api, 'GET /places/reverse': apiError(404, 'place_not_found', 'Brak') })
    render(<MapPage navigate={vi.fn()} />)
    await chooseDestination('pol', /Politechnika/)

    await userEvent.click(screen.getByRole('button', { name: 'Kliknij mapę' }))

    expect(await screen.findByDisplayValue('Wybrany punkt na mapie')).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Skąd' })).toHaveValue('Wybrany punkt na mapie')
    expect(screen.getByRole('combobox', { name: 'Dokąd' })).toHaveValue('Politechnika')
  })
})

describe('MapPage: vehicles, stops and saving', () => {
  it('shows only the vehicles of the lines in the chosen variant', async () => {
    stubLocation('ok')
    const vehicle = {
      vehicle_id: 7,
      line: '6',
      headsign: 'Łostowice',
      lat: 54.36,
      lon: 18.62,
      delay_seconds: 0,
      speed_kmh: 20,
      direction: 1,
      updated_at: '2026-11-13T07:40:00+01:00',
    }
    const mock = mockRoutes({ ...api, 'GET /vehicles': { body: [vehicle] } })
    render(<MapPage navigate={vi.fn()} />)
    await screen.findByDisplayValue('Moja lokalizacja')
    await chooseDestination('pol', /Politechnika/)

    await waitFor(() => expect(mapProps().vehicles).toEqual([vehicle]))
    const query = new URL(String(calls(mock, '/vehicles')[0][0])).searchParams
    expect(query.get('lines')).toBe('6')
    expect(query.has('south')).toBe(false)
  })

  it('shows all vehicles in view on request and loads stops after zooming in', async () => {
    stubLocation('none')
    const mock = mockRoutes({
      ...api,
      'GET /stops/in-bounds': { body: [{ name: 'Polanki', lat: 54.35, lon: 18.6, stop_count: 2 }] },
    })
    render(<MapPage navigate={vi.fn()} />)

    await userEvent.click(screen.getByRole('button', { name: 'Zmień widok' }))
    await waitFor(() => expect(mapProps().stops).toHaveLength(1))
    expect(calls(mock, '/vehicles')).toHaveLength(0) // bez wybranego wariantu pojazdy są tylko na życzenie

    await userEvent.click(screen.getByRole('checkbox', { name: /wszystkie pojazdy/ }))

    await waitFor(() => expect(calls(mock, '/vehicles')).toHaveLength(1))
    const query = new URL(String(calls(mock, '/vehicles')[0][0])).searchParams
    expect(query.get('south')).toBe('54.3')
    expect(query.has('lines')).toBe(false)
  })

  it('says when vehicle positions are unavailable', async () => {
    stubLocation('none')
    mockRoutes({ ...api, 'GET /vehicles': apiError(503, 'live_unavailable', 'Brak') })
    render(<MapPage navigate={vi.fn()} />)
    await userEvent.click(screen.getByRole('button', { name: 'Zmień widok' }))

    await userEvent.click(screen.getByRole('checkbox', { name: /wszystkie pojazdy/ }))

    expect(await screen.findByText(/Pozycje pojazdów chwilowo niedostępne/)).toBeInTheDocument()
  })

  it('saves the searched connection as a route', async () => {
    stubLocation('ok')
    const navigate = vi.fn()
    const mock = mockRoutes({
      ...api,
      'GET /places/reverse': apiError(404, 'place_not_found', 'Brak'),
      'POST /routes': { status: 201, body: { ...ROUTE, id: 7 } },
    })
    render(<MapPage navigate={navigate} />)
    await screen.findByDisplayValue('Moja lokalizacja')
    await chooseDestination('gale', /Galeria Bałtycka/)

    await userEvent.click(await screen.findByRole('button', { name: 'Zapisz jako moją trasę' }))

    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/trasy/7'))
    const post = mock.mock.calls.find(([, init]) => init?.method === 'POST')
    expect(JSON.parse(String(post?.[1]?.body)).name).toBe('Moja lokalizacja → Galeria Bałtycka')
  })

  it('saves "Moja lokalizacja" under its address when the geocoder knows it', async () => {
    stubLocation('ok')
    const navigate = vi.fn()
    const mock = mockRoutes({
      ...api,
      'GET /places/reverse': {
        body: { label: 'Grunwaldzka 141', subtitle: '', lat: 54.38, lon: 18.6, kind: 'address' },
      },
      'POST /routes': { status: 201, body: { ...ROUTE, id: 8 } },
    })
    render(<MapPage navigate={navigate} />)
    await screen.findByDisplayValue('Moja lokalizacja')
    await chooseDestination('gale', /Galeria Bałtycka/)

    await userEvent.click(await screen.findByRole('button', { name: 'Zapisz jako moją trasę' }))

    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/trasy/8'))
    const post = mock.mock.calls.find(([, init]) => init?.method === 'POST')
    const body = JSON.parse(String(post?.[1]?.body))
    expect(body.name).toBe('Grunwaldzka 141 → Galeria Bałtycka')
    expect(body.origin.label).toBe('Grunwaldzka 141')
  })

  it('shows why a route could not be saved', async () => {
    stubLocation('ok')
    mockRoutes({ ...api, 'POST /routes': apiError(409, 'route_limit', 'Limit tras') })
    render(<MapPage navigate={vi.fn()} />)
    await screen.findByDisplayValue('Moja lokalizacja')
    await chooseDestination('pol', /Politechnika/)

    await userEvent.click(await screen.findByRole('button', { name: 'Zapisz jako moją trasę' }))

    expect(await screen.findByText('Limit tras')).toBeInTheDocument()
  })

  it('cycles mobile sheet height detents on handle click and touch swipe', async () => {
    stubLocation('none')
    mockRoutes(api)
    render(<MapPage navigate={vi.fn()} />)

    const region = screen.getByRole('region', { name: 'Planer trasy' })
    const handle = screen.getByRole('button', { name: /Zmień wysokość panelu planera/i })
    expect(region).toHaveClass('planner--half')

    await userEvent.click(handle)
    expect(region).toHaveClass('planner--full')

    await userEvent.click(handle)
    expect(region).toHaveClass('planner--peek')

    await userEvent.click(handle)
    expect(region).toHaveClass('planner--half')
  })

  it('switches the vehicles displayed on the map when opening a saved route from "Moje trasy"', async () => {
    stubLocation('ok')
    const base = variant()
    const busRide = {
      ...(base.legs[1] as Extract<(typeof base.legs)[number], { type: 'ride' }>),
      line: '122',
      kind: 'bus' as const,
    }
    const savedVariant = variant({ legs: [base.legs[0], busRide] })
    const tramVehicle = {
      vehicle_id: 7,
      line: '6',
      headsign: 'Łostowice',
      lat: 54.36,
      lon: 18.62,
      delay_seconds: 0,
      speed_kmh: 20,
      direction: 1,
      updated_at: '2026-11-13T07:40:00+01:00',
    }
    const busVehicle = {
      ...tramVehicle,
      vehicle_id: 19,
      line: '122',
      headsign: 'Sopot Przylesie',
    }
    const mock = mockRoutes({
      ...api,
      'GET /routes/1': { body: ROUTE },
      'GET /routes/1/rules': { body: [] },
      'GET /routes/1/journeys': { body: journeys([savedVariant]) },
      'GET /vehicles': (url) => {
        const line = url.searchParams.get('lines')
        return { body: line === '122' ? [busVehicle] : [tramVehicle] }
      },
    })
    const { rerender } = render(<MapPage navigate={vi.fn()} currentPath="/" />)
    await screen.findByDisplayValue('Moja lokalizacja')
    await chooseDestination('pol', /Politechnika/)
    await waitFor(() => expect(mapProps().vehicles).toEqual([tramVehicle]))

    rerender(<MapPage navigate={vi.fn()} currentPath="/trasy/1" />)

    expect(await screen.findByRole('heading', { name: 'Dom → Politechnika' })).toBeInTheDocument()
    await waitFor(() => expect(mapProps().vehicles).toEqual([busVehicle]))
    const lastVehicleUrl = new URL(String(calls(mock, '/vehicles').at(-1)?.[0]))
    expect(lastVehicleUrl.searchParams.get('lines')).toBe('122')
  })
})

describe('MapPage: Grafit layout details', () => {
  it('provides dimmed alternative route segments and compact placeholders', async () => {
    stubLocation('ok')
    const second = variant({ leave_at: '2026-11-13T07:55:00+01:00', labels: ['leave_later'] })
    mockRoutes({ ...api, 'GET /journeys': { body: journeys([variant(), second]) } })
    render(<MapPage navigate={vi.fn()} />)

    expect(screen.getByRole('combobox', { name: 'Skąd' })).toHaveAttribute(
      'placeholder',
      'Przystanek lub ulica',
    )
    await chooseDestination('pol', /Politechnika/)
    await screen.findByRole('region', { name: 'Kiedy wyjść' })
    expect((mapProps().secondarySegments ?? []).length).toBeGreaterThan(0)
  })
})

describe('MapPage: header navigation while the assistant is open', () => {
  it.each([
    ['Mapa', '#/'],
    ['Moje trasy', '#/trasy'],
  ])('closes the assistant and follows the %s link', async (name, hash) => {
    stubLocation('none')
    window.location.hash = '#/trasy'
    mockRoutes({
      ...api,
      'GET /routes': { body: [ROUTE] },
      'GET /assistant': { body: { enabled: true, provider: 'gemini', demo_url: null } },
    })
    const header = (
      <>
        <BrandMarkLink />
        <MainNav currentPath="/trasy" />
      </>
    )
    render(<MapPage navigate={vi.fn()} currentPath="/trasy" embeddedHeader={header} />)

    await userEvent.click(screen.getByRole('button', { name: 'Otwórz asystenta głosowego' }))
    const overlay = 'Powiedz, skąd i dokąd chcesz jechać'
    expect(screen.getByRole('region', { name: overlay })).toBeInTheDocument()

    await userEvent.click(screen.getByRole('link', { name }))

    expect(screen.queryByRole('region', { name: overlay })).not.toBeInTheDocument()
    expect(window.location.hash).toBe(hash)
  })
})

describe('MapPage: header voice trigger and scoped inline assistant overlay', () => {
  it('renders only a trigger in header, dims only planner body while keeping map active, restores focus on Esc, and applies picked proposal', async () => {
    stubLocation('none')
    const navigate = vi.fn()
    const header = (
      <>
        <BrandMarkLink />
        <MainNav currentPath="/trasy" />
      </>
    )
    const mock = mockRoutes({
      ...api,
      'GET /routes': { body: [ROUTE] },
      'GET /assistant': { body: { enabled: true, provider: 'gemini', demo_url: null } },
      'POST /assistant': {
        body: {
          kind: 'proposals',
          heard: 'spod galerii na plażę',
          message: 'Wybrałem najszybszą trasę.',
          question: null,
          options: [],
          proposals: [
            {
              label: 'Plaża Brzeźno',
              reason: 'Bezpośredni tramwaj',
              origin: {
                label: 'Galeria Bałtycka',
                subtitle: '',
                lat: 54.38,
                lon: 18.6,
                kind: 'place',
              },
              via: null,
              destination: {
                label: 'Plaża Brzeźno',
                subtitle: '',
                lat: 54.41,
                lon: 18.62,
                kind: 'place',
              },
              depart_in_minutes: 0,
              summary: {
                leave_at: '2026-11-13T10:02:00+01:00',
                arrive_at: '2026-11-13T10:24:00+01:00',
                duration_minutes: 22,
                transfers: 0,
                walk_minutes: 4,
                lines: ['8'],
                source: 'scheduled',
              },
            },
          ],
        },
      },
    })

    render(<MapPage navigate={navigate} currentPath="/trasy" embeddedHeader={header} />)

    expect(screen.queryByText('Mów do asystenta')).not.toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: 'Główna nawigacja' })
    const trigger = screen.getByRole('button', { name: 'Otwórz asystenta głosowego' })
    expect(nav.contains(trigger)).toBe(false)
    expect(trigger.closest('header')?.contains(nav)).toBe(true)

    const planner = screen.getByRole('region', { name: 'Planer trasy' })
    expect(planner).not.toHaveClass('planner--dimmed', 'planner--voice')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

    await userEvent.click(trigger)
    const overlay = screen.getByRole('region', { name: 'Powiedz, skąd i dokąd chcesz jechać' })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(planner.contains(overlay)).toBe(true)
    expect(planner).toHaveClass('planner--dimmed', 'planner--voice')
    expect(planner.querySelector('.planner__body')).toHaveAttribute('inert')
    expect(screen.getByRole('button', { name: 'Kliknij mapę' }).closest('[inert]')).toBeNull()
    expect(trigger).toHaveAttribute('aria-expanded', 'true')

    await userEvent.keyboard('{Escape}')
    expect(
      screen.queryByRole('region', { name: 'Powiedz, skąd i dokąd chcesz jechać' }),
    ).not.toBeInTheDocument()
    expect(planner).not.toHaveClass('planner--dimmed', 'planner--voice')
    expect(planner.querySelector('.planner__body')).not.toHaveAttribute('inert')
    expect(trigger).toHaveFocus()

    await userEvent.click(trigger)
    await userEvent.type(screen.getByLabelText('Napisz do asystenta'), 'spod galerii na plażę')
    await userEvent.click(screen.getByRole('button', { name: 'Zapytaj' }))
    await userEvent.click(await screen.findByRole('button', { name: /Plaża Brzeźno/ }))

    expect(navigate).toHaveBeenCalledWith('/')
    expect(
      screen.queryByRole('region', { name: 'Powiedz, skąd i dokąd chcesz jechać' }),
    ).not.toBeInTheDocument()
    await waitFor(() => expect(calls(mock, '/journeys').length).toBeGreaterThan(0))
  })
})

describe('MapPage: choosing a trip proposed by the assistant', () => {
  const hit = (label: string, lat: number, lon: number) => ({
    label,
    subtitle: '',
    lat,
    lon,
    kind: 'place' as const,
  })
  const proposal = (overrides: Record<string, unknown> = {}) => ({
    label: 'Plaża Brzeźno',
    reason: 'Bezpośredni tramwaj',
    origin: hit('Galeria Bałtycka', 54.38, 18.6),
    via: null,
    destination: hit('Plaża Brzeźno', 54.41, 18.62),
    depart_in_minutes: 0,
    summary: null,
    ...overrides,
  })
  const ask = async (text: string) => {
    await userEvent.click(screen.getByRole('button', { name: 'Otwórz asystenta głosowego' }))
    await userEvent.type(screen.getByLabelText('Napisz do asystenta'), text)
    await userEvent.click(screen.getByRole('button', { name: 'Zapytaj' }))
  }
  const assistantReply = (proposals: unknown[]) => ({
    body: {
      kind: 'proposals',
      heard: 'test',
      message: 'Propozycje.',
      question: null,
      options: [],
      proposals,
    },
  })

  it('fills start, via and destination, uses the proposed departure time and searches', async () => {
    stubLocation('denied')
    const mock = mockRoutes({
      ...api,
      'GET /assistant': { body: { enabled: true, provider: 'gemini', demo_url: null } },
      'POST /assistant': assistantReply([
        proposal({ via: hit('Wrzeszcz PKP', 54.381, 18.604), depart_in_minutes: 25 }),
      ]),
    })
    render(<MapPage navigate={vi.fn()} />)

    await ask('przez Wrzeszcz za pół godziny')
    await userEvent.click(await screen.findByRole('button', { name: /Plaża Brzeźno/ }))

    expect(screen.getByRole('combobox', { name: 'Skąd' })).toHaveValue('Galeria Bałtycka')
    expect(screen.getByRole('combobox', { name: 'Przez' })).toHaveValue('Wrzeszcz PKP')
    expect(screen.getByRole('combobox', { name: 'Dokąd' })).toHaveValue('Plaża Brzeźno')
    await waitFor(() => expect(calls(mock, '/journeys').length).toBeGreaterThan(0))
    const url = new URL(String(calls(mock, '/journeys').at(-1)?.[0]))
    expect(url.searchParams.get('via_lat')).toBe('54.381')
    expect(url.searchParams.get('depart_at')).toBeTruthy() // godzina z propozycji, nie „teraz”
    expect(mapProps().via).toEqual({ label: 'Wrzeszcz PKP', lat: 54.381, lon: 18.604 })
  })

  it('clears a via point typed earlier when the chosen proposal has none, and goes back to "now"', async () => {
    stubLocation('denied')
    const mock = mockRoutes({
      ...api,
      'GET /assistant': { body: { enabled: true, provider: 'gemini', demo_url: null } },
      'POST /assistant': assistantReply([proposal()]),
    })
    render(<MapPage navigate={vi.fn()} />)
    await userEvent.click(screen.getByRole('button', { name: '+ Dodaj punkt pośredni' }))
    await userEvent.type(screen.getByRole('combobox', { name: 'Przez' }), 'Wrzesz')
    await userEvent.click(screen.getByRole('radio', { name: 'Za 15 min' }))

    await ask('na plażę')
    await userEvent.click(await screen.findByRole('button', { name: /Plaża Brzeźno/ }))

    expect(screen.queryByRole('combobox', { name: 'Przez' })).not.toBeInTheDocument() // pole się zamknęło
    await userEvent.click(screen.getByRole('button', { name: '+ Dodaj punkt pośredni' }))
    expect(screen.getByRole('combobox', { name: 'Przez' })).toHaveValue('') // bez starego tekstu
    expect(mapProps().via).toBeNull()
    expect(screen.getByRole('radio', { name: 'Teraz' })).toBeChecked()
    await waitFor(() => expect(calls(mock, '/journeys').length).toBeGreaterThan(0))
    const url = new URL(String(calls(mock, '/journeys').at(-1)?.[0]))
    expect(url.searchParams.has('via_lat')).toBe(false)
    expect(url.searchParams.has('depart_at')).toBe(false) // wyjście od razu, jak w propozycji
  })
})
