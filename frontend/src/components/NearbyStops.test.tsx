import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { NearbyStop } from '../api/types'
import { apiError, mockRoutes } from '../test/api'
import { NearbyStops } from './NearbyStops'

afterEach(() => vi.unstubAllGlobals())

const departure = (overrides: Partial<NearbyStop['departures'][number]> = {}) => ({
  line: '6',
  route_id: '6',
  kind: 'tram' as const,
  headsign: 'Łostowice',
  trip_id: 't1',
  scheduled_at: '2026-11-13T07:46:00+01:00',
  expected_at: '2026-11-13T07:48:00+01:00',
  delay_seconds: 120,
  minutes_until: 4,
  source: 'realtime' as const,
  ...overrides,
})

const stop = (id: number, departures: NearbyStop['departures']): NearbyStop => ({
  id,
  name: `Dworzec Główny 0${id}`,
  lat: 54.356,
  lon: 18.643,
  distance_m: 120 * id,
  walk_seconds: 120,
  walk_minutes: 2 * id,
  lines: ['6'],
  departures,
})

describe('NearbyStops', () => {
  it('says that times are scheduled when no stop has live data', async () => {
    mockRoutes({
      'GET /stops/nearby': {
        body: [
          { ...stop(1, [departure({ source: 'scheduled', delay_seconds: null })]), live: false },
        ],
      },
    })

    render(<NearbyStops lat={54.356} lon={18.643} />)

    expect(await screen.findByText(/dane na żywo są teraz niedostępne/)).toBeInTheDocument()
  })

  it('does not warn when at least one stop has live data', async () => {
    mockRoutes({
      'GET /stops/nearby': {
        body: [
          { ...stop(1, [departure()]), live: true },
          { ...stop(2, []), live: false },
        ],
      },
    })

    render(<NearbyStops lat={54.356} lon={18.643} />)

    expect(await screen.findByText('Dworzec Główny 01')).toBeInTheDocument()
    expect(screen.queryByText(/dane na żywo są teraz niedostępne/)).not.toBeInTheDocument()
  })

  it('shows nearby stops with lines, minutes until departure and live delays', async () => {
    const mock = mockRoutes({
      'GET /stops/nearby': {
        body: [
          stop(1, [
            departure(),
            departure({
              trip_id: 't2',
              line: '122',
              kind: 'bus',
              minutes_until: 0,
              source: 'scheduled',
              delay_seconds: null,
            }),
            departure({ trip_id: 't3', delay_seconds: 10 }),
            departure({ trip_id: 't4', delay_seconds: -120 }),
          ]),
          stop(2, []),
        ],
      },
    })

    render(<NearbyStops lat={54.356} lon={18.643} />)

    expect(await screen.findByText('Dworzec Główny 01')).toBeInTheDocument()
    expect(screen.getByText('120 m, pieszo ok. 2 min')).toBeInTheDocument()
    expect(screen.getAllByLabelText('Tramwaj 6')).toHaveLength(3)
    expect(screen.getByLabelText('Autobus 122')).toBeInTheDocument()
    expect(screen.getAllByText('za 4 min')).toHaveLength(3)
    expect(screen.getByText('teraz')).toBeInTheDocument()
    expect(screen.getByText('na żywo, +2 min')).toBeInTheDocument()
    expect(screen.getByText('na żywo, o czasie')).toBeInTheDocument()
    expect(screen.getByText('na żywo, -2 min')).toBeInTheDocument()
    expect(screen.getByText('rozkład')).toBeInTheDocument()
    expect(screen.getByText('Brak odjazdów w najbliższym czasie.')).toBeInTheDocument()
    const query = new URL(String(mock.mock.calls[0][0])).searchParams
    expect(query.get('radius')).toBe('600')
  })

  it('limits the list and says when nothing is near', async () => {
    mockRoutes({ 'GET /stops/nearby': { body: [stop(1, []), stop(2, []), stop(3, [])] } })
    const { unmount } = render(<NearbyStops lat={54.3} lon={18.6} limit={2} />)
    await screen.findByText('Dworzec Główny 01')
    expect(screen.queryByText('Dworzec Główny 03')).toBeNull()
    unmount()

    mockRoutes({ 'GET /stops/nearby': { body: [] } })
    render(<NearbyStops lat={54.3} lon={18.6} />)
    expect(await screen.findByText(/nie ma przystanków ZTM/)).toBeInTheDocument()
  })

  it('reports errors and refreshes on demand', async () => {
    let attempts = 0
    const mock = mockRoutes({
      'GET /stops/nearby': () =>
        ++attempts === 1 ? apiError(503, 'timetable_unavailable', 'Brak rozkładu') : { body: [] },
    })
    render(<NearbyStops lat={54.3} lon={18.6} />)

    expect(await screen.findByText('Brak rozkładu')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Odśwież' }))

    expect(await screen.findByText(/nie ma przystanków ZTM/)).toBeInTheDocument()
    expect(mock).toHaveBeenCalledTimes(2)
  })
})
