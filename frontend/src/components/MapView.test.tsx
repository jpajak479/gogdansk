import { fireEvent, render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { Vehicle } from '../api/types'
import { place } from '../test/api'
import { MapView } from './MapView'

const vehicle = (id: number, line: string, lat = 54.36): Vehicle => ({
  vehicle_id: id,
  line,
  headsign: 'Łostowice',
  lat,
  lon: 18.6,
  delay_seconds: 0,
  speed_kmh: 10,
  direction: 0,
  updated_at: '2026-11-13T07:40:00+01:00',
})

const base = {
  origin: null,
  destination: null,
  userLocation: null,
  segments: [],
  stops: [],
  vehicles: [],
  fitKey: '',
  onMapClick: vi.fn(),
  onViewChange: vi.fn(),
}

describe('MapView', () => {
  it('creates an accessible map and reports the visible area', () => {
    const onViewChange = vi.fn()

    const { getByRole } = render(<MapView {...base} onViewChange={onViewChange} />)

    expect(getByRole('application', { name: 'Mapa Gdańska' })).toHaveClass('leaflet-container')
    expect(onViewChange).toHaveBeenCalled()
    const [bounds, zoom] = onViewChange.mock.calls[0]
    expect(zoom).toBe(13)
    // jsdom nie ma rozmiaru elementów, więc obszar jest zdegenerowany; sprawdzamy środek Gdańska
    expect(bounds.south).toBeCloseTo(54.372, 1)
    expect(bounds.west).toBeCloseTo(18.612, 1)
  })

  it('reports clicks with the clicked coordinates', () => {
    const onMapClick = vi.fn()
    const { getByRole } = render(<MapView {...base} onMapClick={onMapClick} />)

    fireEvent.click(getByRole('application'), { clientX: 5, clientY: 5 })

    expect(onMapClick).toHaveBeenCalledTimes(1)
    const [lat, lon] = onMapClick.mock.calls[0]
    expect(lat).toBeGreaterThan(54)
    expect(lon).toBeGreaterThan(18)
  })

  it('marks the start, intermediate via, and destination, and hides the start pin when it is my own location', () => {
    const origin = place('Dom', 54.35, 18.64)
    const via = place('Wrzeszcz', 54.37, 18.61)
    const destination = place('Galeria <b>Bałtycka</b>', 54.38, 18.6)
    const view = render(<MapView {...base} origin={origin} via={via} destination={destination} />)

    expect(view.container.querySelector('.map-pin--from')).toHaveTextContent('A')
    expect(view.container.querySelector('.map-pin--via')).toHaveTextContent('C')
    expect(view.container.querySelector('.map-pin--to')).toHaveTextContent('B')

    view.rerender(
      <MapView
        {...base}
        origin={{ ...origin, label: 'Moja lokalizacja' }}
        via={null}
        destination={destination}
        userLocation={[54.35, 18.64]}
      />,
    )
    expect(view.container.querySelector('.map-pin--from')).toBeNull()
    expect(view.container.querySelector('.map-pin--via')).toBeNull()
    expect(view.container.querySelector('.map-pin--to')).not.toBeNull()
  })

  it('moves existing vehicles instead of recreating them and removes the missing ones', () => {
    const view = render(
      <MapView {...base} vehicles={[vehicle(1, '122'), vehicle(2, '<i>6</i>')]} />,
    )
    const first = view.container.querySelector('.map-vehicle')
    expect(view.container.querySelectorAll('.map-vehicle')).toHaveLength(2)
    expect(view.container.querySelector('.map-vehicle-widget')).toHaveTextContent(
      'o czasie · 10 km/h',
    )
    expect(view.container.innerHTML).not.toContain('<i>6</i>') // numer linii jest zabezpieczony przed HTML

    view.rerender(
      <MapView
        {...base}
        vehicles={[{ ...vehicle(1, '122', 54.37), delay_seconds: 180, speed_kmh: 35 }]}
      />,
    )

    expect(view.container.querySelectorAll('.map-vehicle')).toHaveLength(1)
    expect(view.container.querySelector('.map-vehicle')).toBe(first)
    expect(view.container.querySelector('.map-vehicle-widget')).toHaveTextContent('+3m · 35 km/h')
  })

  it('opens a live telemetry widget card when clicking a vehicle and updates it live', () => {
    const view = render(
      <MapView
        {...base}
        vehicles={[
          { ...vehicle(1, '6'), headsign: 'Jelitkowo', delay_seconds: 120, speed_kmh: 24 },
        ]}
      />,
    )

    const markerEl = view.container.querySelector('.map-vehicle') as HTMLElement
    fireEvent.click(markerEl)

    const card = view.container.querySelector('.vehicle-card')
    expect(card).not.toBeNull()
    expect(card).toHaveTextContent('Tramwaj linii 6')
    expect(card).toHaveTextContent('→ Jelitkowo')
    expect(card).toHaveTextContent('Opóźniony +2 min')
    expect(card).toHaveTextContent('24 km/h')

    view.rerender(
      <MapView
        {...base}
        vehicles={[
          { ...vehicle(1, '6', 54.365), headsign: 'Jelitkowo', delay_seconds: 0, speed_kmh: 0 },
        ]}
      />,
    )
    expect(view.container.querySelector('.vehicle-card')).toHaveTextContent('Na czas')
    expect(view.container.querySelector('.vehicle-card')).toHaveTextContent('Postój')
  })

  it('animates vehicle movement smoothly unless reduced motion is requested', () => {
    const callbacks: FrameRequestCallback[] = []
    vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => {
      callbacks.push(cb)
      return callbacks.length
    })
    vi.stubGlobal('cancelAnimationFrame', vi.fn())
    vi.stubGlobal('matchMedia', () => ({ matches: false }))

    const view = render(<MapView {...base} vehicles={[vehicle(1, '122', 54.36)]} />)
    view.rerender(<MapView {...base} vehicles={[vehicle(1, '122', 54.37)]} />)

    expect(callbacks.length).toBeGreaterThan(0)
    callbacks.at(-1)?.(performance.now() + 2000)
    expect(view.container.querySelector('.map-vehicle')).not.toBeNull()

    vi.unstubAllGlobals()
  })

  it('draws route segments and stops, and clears them when they disappear', () => {
    const segments = [
      {
        kind: 'bus' as const,
        points: [
          [54.3, 18.5],
          [54.4, 18.6],
        ] as [number, number][],
      },
      {
        kind: 'walk' as const,
        points: [
          [54.4, 18.6],
          [54.41, 18.61],
        ] as [number, number][],
      },
    ]
    const stops = [{ name: 'Polanki', lat: 54.35, lon: 18.6, stop_count: 2 }]
    const view = render(<MapView {...base} segments={segments} stops={stops} fitKey="a" />)

    expect(
      view.container.querySelectorAll('path.leaflet-interactive').length,
    ).toBeGreaterThanOrEqual(3)
    expect(view.container.querySelector('path.route-core--bus')).toHaveAttribute(
      'stroke',
      '#20341a',
    )
    expect(view.container.querySelector('path.route-flow--bus')).toHaveAttribute(
      'stroke',
      '#dbe7cf',
    )

    view.rerender(<MapView {...base} segments={[]} stops={[]} fitKey="b" />)
    expect(view.container.querySelectorAll('path.leaflet-interactive')).toHaveLength(0)
  })

  it('fits the view to the places, to a single point or to my location', () => {
    const view = render(<MapView {...base} fitKey="" />)
    view.rerender(<MapView {...base} origin={place('A', 54.35, 18.64)} fitKey="one" />)
    view.rerender(
      <MapView
        {...base}
        origin={place('A', 54.35, 18.64)}
        destination={place('B', 54.4, 18.5)}
        fitKey="two"
      />,
    )
    view.rerender(<MapView {...base} userLocation={[54.36, 18.62]} fitKey="me" />)
    view.rerender(<MapView {...base} fitKey="nothing" />) // nic do pokazania: widok się nie zmienia

    expect(view.container.querySelector('.leaflet-container')).not.toBeNull()
  })

  it('removes the map when unmounted', () => {
    const view = render(<MapView {...base} />)

    view.unmount()

    expect(document.querySelector('.leaflet-container')).toBeNull()
  })

  it('updates route stroke colors when switching active design variant', async () => {
    const { fireEvent, screen: rtlScreen } = await import('@testing-library/react')
    const { DesignVariantProvider } = await import('../lib/designVariants')
    const { DesignSwitcher } = await import('./DesignSwitcher')
    window.localStorage.clear()
    window.history.replaceState(null, '', '/')

    const segments = [
      {
        kind: 'bus' as const,
        points: [
          [54.35, 18.64],
          [54.36, 18.65],
        ] as [number, number][],
      },
      {
        kind: 'tram' as const,
        points: [
          [54.36, 18.65],
          [54.37, 18.66],
        ] as [number, number][],
      },
    ]

    const view = render(
      <DesignVariantProvider>
        <DesignSwitcher />
        <MapView {...base} segments={segments} fitKey="theme-test" />
      </DesignVariantProvider>,
    )

    expect(view.container.querySelector('path.route-core--bus')).toHaveAttribute(
      'stroke',
      '#20341a',
    )

    fireEvent.click(rtlScreen.getByRole('button', { name: 'Krem' }))
    expect(view.container.querySelector('path.route-core--bus')).toHaveAttribute(
      'stroke',
      '#3b2418',
    )
    expect(view.container.querySelector('path.route-core--tram')).toHaveAttribute(
      'stroke',
      '#aa5a16',
    )

    fireEvent.click(rtlScreen.getByRole('button', { name: 'Grafit' }))
    expect(view.container.querySelector('path.route-core--bus')).toHaveAttribute(
      'stroke',
      '#25527a',
    )
    expect(view.container.querySelector('path.route-core--tram')).toHaveAttribute(
      'stroke',
      '#ff5a1f',
    )
    window.localStorage.clear()
  })
})
