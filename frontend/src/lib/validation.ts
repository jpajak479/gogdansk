import type { Place } from '../api/types'

export interface RouteErrors {
  name?: string
  origin?: string
  via?: string
  destination?: string
}

export function validateRoute(
  name: string,
  origin: Place | null,
  destination: Place | null,
  via: Place | null = null,
): RouteErrors {
  const errors: RouteErrors = {}
  if (!name.trim()) errors.name = 'Podaj nazwę trasy, np. „Dom → Praca”.'
  else if (name.trim().length > 80) errors.name = 'Nazwa może mieć najwyżej 80 znaków.'
  if (!origin) errors.origin = 'Wybierz przystanek startowy z podpowiedzi.'
  if (!destination) errors.destination = 'Wybierz przystanek docelowy z podpowiedzi.'
  if (origin && destination && samePlace(origin, destination))
    errors.destination = SAME_PLACE_MESSAGE
  if (via && ((origin && samePlace(via, origin)) || (destination && samePlace(via, destination))))
    errors.via = SAME_VIA_MESSAGE
  return errors
}

export const SAME_PLACE_MESSAGE = 'Start i cel muszą być różnymi miejscami.'
export const SAME_VIA_MESSAGE = 'Punkt pośredni musi różnić się od startu i celu.'

export function samePlace(a: Place, b: Place): boolean {
  return a.lat === b.lat && a.lon === b.lon
}
