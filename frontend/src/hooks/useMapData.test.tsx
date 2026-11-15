import { renderHook, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiError, mockRoutes } from '../test/api'
import { useStops, useVehicles } from './useMapData'

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const BOUNDS = { south: 54.3, west: 18.5, north: 54.4, east: 18.7 }
const V = { vehicle_id: 1, line: '6' }

describe('useVehicles', () => {
  it('does nothing when disabled', () => {
    const mock = mockRoutes({})

    const { result } = renderHook(() => useVehicles([], BOUNDS, false))

    expect(result.current).toEqual({ vehicles: [], unavailable: false })
    expect(mock).not.toHaveBeenCalled()
  })

  it('waits for the map area when there are no lines', () => {
    const mock = mockRoutes({})

    renderHook(() => useVehicles([], null, true))

    expect(mock).not.toHaveBeenCalled()
  })

  it('polls periodically and stops after unmount', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const mock = mockRoutes({ 'GET /vehicles': { body: [V] } })

    const { result, unmount } = renderHook(() => useVehicles(['6'], null, true))
    await waitFor(() => expect(result.current.vehicles).toEqual([V]))
    await vi.advanceTimersByTimeAsync(5000)
    await waitFor(() => expect(mock.mock.calls.length).toBeGreaterThanOrEqual(2))

    unmount()
    const before = mock.mock.calls.length
    await vi.advanceTimersByTimeAsync(15000)
    expect(mock.mock.calls.length).toBe(before)
  })

  it('skips polling while the tab is hidden', async () => {
    vi.spyOn(document, 'hidden', 'get').mockReturnValue(true)
    const mock = mockRoutes({ 'GET /vehicles': { body: [] } })

    renderHook(() => useVehicles(['6'], null, true))
    await new Promise((resolve) => setTimeout(resolve, 20))

    expect(mock).not.toHaveBeenCalled()
    vi.restoreAllMocks()
  })

  it('keeps the last positions and flags the outage when the request fails', async () => {
    let fail = false
    mockRoutes({
      'GET /vehicles': () => (fail ? apiError(503, 'live_unavailable', 'x') : { body: [V] }),
    })
    vi.useFakeTimers({ shouldAdvanceTime: true })

    const { result } = renderHook(() => useVehicles(['6'], null, true))
    await waitFor(() => expect(result.current.vehicles).toHaveLength(1))
    fail = true
    await vi.advanceTimersByTimeAsync(5000)

    await waitFor(() => expect(result.current.unavailable).toBe(true))
    expect(result.current.vehicles).toHaveLength(1)
  })
})

describe('useStops', () => {
  it('stays empty until the map is zoomed in', () => {
    const mock = mockRoutes({})

    const { result } = renderHook(() => useStops(BOUNDS, 13))

    expect(result.current).toEqual([])
    expect(mock).not.toHaveBeenCalled()
  })

  it('loads the stops of the visible area after zooming in', async () => {
    const stop = { name: 'Polanki', lat: 54.35, lon: 18.6, stop_count: 2 }
    mockRoutes({ 'GET /stops/in-bounds': { body: [stop] } })

    const { result } = renderHook(() => useStops(BOUNDS, 16))

    await waitFor(() => expect(result.current).toEqual([stop]))
  })

  it('ignores a failed request', async () => {
    const mock = mockRoutes({ 'GET /stops/in-bounds': apiError(503, 'x', 'x') })

    const { result } = renderHook(() => useStops(BOUNDS, 16))

    await waitFor(() => expect(mock).toHaveBeenCalled())
    expect(result.current).toEqual([])
  })
})
