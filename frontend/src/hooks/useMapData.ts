import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import type { Bounds, StopGroup, Vehicle } from '../api/types'
import { STOPS_MIN_ZOOM } from '../lib/mapGeometry'

export const VEHICLE_POLL_MS = 5000
const STOPS_DEBOUNCE_MS = 300

export interface VehiclesState {
  vehicles: Vehicle[]
  unavailable: boolean
}

/**
 * Pozycje pojazdów odświeżane co kilka sekund, tylko gdy karta jest widoczna.
 * `lines` zawęża do linii z wybranego wariantu; bez linii pokazujemy pojazdy z widocznego obszaru.
 */
export function useVehicles(
  lines: string[],
  bounds: Bounds | null,
  enabled: boolean,
): VehiclesState {
  const [state, setState] = useState<VehiclesState>({ vehicles: [], unavailable: false })
  const key = lines.join(',')
  const useBounds = lines.length === 0
  const scope = `${enabled}:${useBounds}:${key}`
  const prevScope = useRef(scope)

  useEffect(() => {
    if (prevScope.current !== scope) {
      prevScope.current = scope
      setState({ vehicles: [], unavailable: false })
    }
    if (!enabled || (useBounds && !bounds)) return
    let controller = new AbortController()
    let stopped = false
    const load = () => {
      if (document.hidden) return
      controller.abort()
      controller = new AbortController()
      const signal = controller.signal
      api
        .vehicles(lines, useBounds ? (bounds ?? undefined) : undefined, signal)
        .then((vehicles) => {
          if (!stopped) setState({ vehicles, unavailable: false })
        })
        .catch(() => {
          if (!stopped && !signal.aborted)
            setState((previous) => ({ ...previous, unavailable: true }))
        })
    }
    load()
    const timer = setInterval(load, VEHICLE_POLL_MS)
    return () => {
      stopped = true
      clearInterval(timer)
      controller.abort()
    }
    // `lines` jest reprezentowane przez `key`, a `bounds` zmienia się tylko po zakończeniu ruchu mapy.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, enabled, useBounds, useBounds ? bounds : null])

  return enabled ? state : { vehicles: [], unavailable: false }
}

/** Przystanki z widocznego obszaru, pobierane dopiero po przybliżeniu mapy. */
export function useStops(bounds: Bounds | null, zoom: number): StopGroup[] {
  const [stops, setStops] = useState<StopGroup[]>([])
  const visible = bounds !== null && zoom >= STOPS_MIN_ZOOM

  useEffect(() => {
    if (!visible || !bounds) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      api
        .stopsInBounds(bounds, controller.signal)
        .then(setStops)
        .catch(() => undefined)
    }, STOPS_DEBOUNCE_MS)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [visible, bounds])

  return visible ? stops : []
}
