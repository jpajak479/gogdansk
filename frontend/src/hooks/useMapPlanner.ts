import { useEffect, useMemo, useRef, useState } from 'react'
import type { TouchEvent } from 'react'
import { ApiError, api } from '../api/client'
import type { Bounds, Journeys, Place, Variant } from '../api/types'
import { useStops, useVehicles } from './useMapData'
import type { AsyncState } from './useAsync'
import { NOW, resolveDepartAt } from '../lib/departure'
import type { DepartureChoice } from '../lib/departure'
import { inServiceArea, variantLines, variantSegments } from '../lib/mapGeometry'
import type { LatLng, Segment } from '../lib/mapGeometry'
import { placesText } from '../lib/routeText'
import { samePlace } from '../lib/validation'
import { pickRecommended } from '../lib/variants'

export type SheetMode = 'peek' | 'half' | 'full'

const IDLE: AsyncState<Journeys> = {
  data: null,
  error: null,
  loading: false,
  reload: () => undefined,
}

export const MY_LOCATION = 'Moja lokalizacja'
const PICKED_POINT = 'Wybrany punkt na mapie'

export function useMapPlanner(navigate: (to: string) => void, previewVariant?: Variant | null) {
  const [from, setFrom] = useState<Place | null>(null)
  const [via, setVia] = useState<Place | null>(null)
  const [to, setTo] = useState<Place | null>(null)
  const [me, setMe] = useState<LatLng | null>(null)
  const [locating, setLocating] = useState(false)
  const [choice, setChoice] = useState<DepartureChoice>(NOW)
  const [result, setResult] = useState<AsyncState<Journeys>>(IDLE)
  const [selected, setSelected] = useState(0)
  const [showAll, setShowAll] = useState(false)
  const [sheetMode, setSheetMode] = useState<SheetMode>('half')
  const [view, setView] = useState<{ bounds: Bounds; zoom: number } | null>(null)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const search = useRef<AbortController | null>(null)
  const reverse = useRef<AbortController | null>(null)
  const requested = useRef(false)
  const touchStartY = useRef<number | null>(null)

  // Start: pytamy o lokalizację raz; odmowa nie jest błędem, użytkownik wpisze start sam.
  useEffect(() => {
    if (requested.current || !navigator.geolocation) return
    requested.current = true
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setLocating(false)
        setMe([coords.latitude, coords.longitude])
        // Poza obszarem ZTM lokalizacja nie może być startem: nie wpisujemy jej i nie przesuwamy mapy.
        if (!inServiceArea(coords.latitude, coords.longitude)) return
        setFrom(
          (current) =>
            current ?? { label: MY_LOCATION, lat: coords.latitude, lon: coords.longitude },
        )
      },
      () => setLocating(false),
      { timeout: 8000, maximumAge: 60_000 },
    )
  }, [])

  const customKey = choice.mode === 'custom' ? choice.custom : choice.mode
  const sameStartEnd = from && to ? samePlace(from, to) : false
  const sameVia = Boolean(via && ((from && samePlace(via, from)) || (to && samePlace(via, to))))

  // Wyszukiwanie rusza samo, gdy znamy start i cel.
  useEffect(() => {
    search.current?.abort()
    if (!from || !to || sameStartEnd || sameVia) return
    const controller = new AbortController()
    search.current = controller
    const run = () => {
      setResult({ ...IDLE, loading: true })
      api
        .searchJourneys(from, to, resolveDepartAt(choice), controller.signal, via)
        .then((data) => {
          if (controller.signal.aborted) return
          setSelected(0)
          setResult({ ...IDLE, data })
        })
        .catch((error: unknown) => {
          if (controller.signal.aborted) return
          const apiError =
            error instanceof ApiError ? error : new ApiError(0, 'unknown', 'Nieoczekiwany błąd')
          setResult({ ...IDLE, error: apiError, reload: run })
        })
    }
    run()
    return () => controller.abort()
    // `choice` jest reprezentowane przez `customKey`; `departAt` dla „za 15 min” liczymy w momencie szukania.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [from, via, to, customKey, sameStartEnd, sameVia])

  useEffect(() => () => reverse.current?.abort(), [])

  const variants = useMemo(() => result.data?.variants ?? [], [result.data])
  const recommended = pickRecommended(variants)
  const activeIndex = variants[selected]
    ? selected
    : Math.max(0, variants.indexOf(recommended ?? variants[0]))
  const active = variants[activeIndex] ?? null

  const segments = useMemo(
    () => (active && from && to ? variantSegments(active, from, to) : []),
    [active, from, to],
  )
  const secondarySegments = useMemo<Segment[]>(() => {
    if (!from || !to || variants.length <= 1) return []
    return variants
      .filter((_, index) => index !== activeIndex)
      .slice(0, 4)
      .flatMap((candidate) => variantSegments(candidate, from, to))
  }, [variants, activeIndex, from, to])

  const mapVariant = previewVariant !== undefined ? previewVariant : active
  useEffect(() => {
    if (mapVariant) setShowAll(false)
  }, [mapVariant])
  const variantLineList = useMemo(() => variantLines(mapVariant), [mapVariant])
  const lines = useMemo(() => (showAll ? [] : variantLineList), [showAll, variantLineList])
  const vehicles = useVehicles(lines, view?.bounds ?? null, variantLineList.length > 0 || showAll)
  const stops = useStops(view?.bounds ?? null, view?.zoom ?? 0)

  const fitKey = [
    from?.lat,
    from?.lon,
    via?.lat,
    via?.lon,
    to?.lat,
    to?.lon,
    active ? `${activeIndex}:${active.leave_at}` : '',
  ]
    .filter((part) => part !== undefined && part !== '')
    .join('|')

  // Kliknięcie w mapę wybiera cel (albo start, jeśli go brakuje); nazwę miejsca dopisujemy po chwili.
  const pick = (lat: number, lon: number) => {
    const place: Place = { label: PICKED_POINT, lat, lon }
    const asStart = !from && to !== null
    if (asStart) setFrom(place)
    else setTo(place)
    reverse.current?.abort()
    const controller = new AbortController()
    reverse.current = controller
    api
      .reversePlace(lat, lon, controller.signal)
      .then((hit) => {
        const named: Place = { label: hit.label, lat, lon }
        if (!controller.signal.aborted) (asStart ? setFrom : setTo)(named)
      })
      .catch(() => undefined) // bez nazwy zostaje „Wybrany punkt na mapie”
  }

  const locate = () => {
    if (!navigator.geolocation) return
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setLocating(false)
        setMe([coords.latitude, coords.longitude])
        if (inServiceArea(coords.latitude, coords.longitude)) {
          setFrom({ label: MY_LOCATION, lat: coords.latitude, lon: coords.longitude })
        }
      },
      () => setLocating(false),
    )
  }

  const swap = () => {
    setFrom(to)
    setTo(from)
  }

  const withAddress = async (place: Place): Promise<Place> => {
    if (place.label !== MY_LOCATION) return place
    try {
      const hit = await api.reversePlace(place.lat, place.lon)
      return { ...place, label: hit.label }
    } catch {
      return place
    }
  }

  const save = async () => {
    if (!from || !to) return
    setSaveError(null)
    setSaving(true)
    try {
      const [origin, destination, resolvedVia] = await Promise.all([
        withAddress(from),
        withAddress(to),
        via ? withAddress(via) : Promise.resolve(null),
      ])
      const saved = await api.createRoute({
        name: placesText({ origin, via: resolvedVia, destination }).slice(0, 80),
        origin,
        via: resolvedVia,
        destination,
      })
      navigate(`/trasy/${saved.id}`)
    } catch (error) {
      setSaveError(error instanceof ApiError ? error.message : 'Nie udało się zapisać trasy.')
    } finally {
      setSaving(false)
    }
  }

  const cycleSheet = () => {
    setSheetMode((mode) => (mode === 'peek' ? 'half' : mode === 'half' ? 'full' : 'peek'))
  }

  const onGrabStart = (event: TouchEvent<HTMLButtonElement>) => {
    touchStartY.current = event.touches[0]?.clientY ?? null
  }

  const onGrabEnd = (event: TouchEvent<HTMLButtonElement>) => {
    const startY = touchStartY.current
    const endY = event.changedTouches[0]?.clientY
    touchStartY.current = null
    if (startY === null || endY === undefined) return
    const delta = endY - startY
    if (Math.abs(delta) < 28) return
    if (delta < 0) setSheetMode((mode) => (mode === 'peek' ? 'half' : 'full'))
    else setSheetMode((mode) => (mode === 'full' ? 'half' : 'peek'))
  }

  const outside = me !== null && !inServiceArea(me[0], me[1])

  return {
    from,
    setFrom,
    via,
    setVia,
    to,
    setTo,
    me,
    outside,
    locating,
    choice,
    setChoice,
    result,
    variants,
    active,
    segments,
    secondarySegments,
    vehicles,
    stops,
    showAll,
    setShowAll,
    sheetMode,
    setView,
    fitKey,
    sameStartEnd,
    sameVia,
    saveError,
    saving,
    pick,
    locate,
    swap,
    save,
    setSelected,
    cycleSheet,
    onGrabStart,
    onGrabEnd,
  }
}
