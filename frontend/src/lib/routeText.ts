import type { Place } from '../api/types'

interface Ends {
  origin: Place
  via?: Place | null
  destination: Place
}

/** „Skąd → Dokąd” (lub „Skąd → Przez → Dokąd”) z etykiet miejsc. */
export function placesText({ origin, via, destination }: Ends): string {
  return via
    ? `${origin.label} → ${via.label} → ${destination.label}`
    : `${origin.label} → ${destination.label}`
}

/** Podtytuł zapisanej trasy; `null`, gdy byłby powtórzeniem nazwy (np. nazwa nadana automatycznie). */
export function routeSubtitle(route: Ends & { name: string }): string | null {
  const text = placesText(route)
  return text === route.name.trim() ? null : text
}
