import { useCallback, useEffect, useState } from 'react'

/** Dopasowuje ścieżkę do wzorca z parametrami (`/trasy/:id`); zwraca parametry albo null. */
export function matchRoute(path: string, pattern: string): Record<string, string> | null {
  const pathParts = path.split('/').filter(Boolean)
  const patternParts = pattern.split('/').filter(Boolean)
  if (pathParts.length !== patternParts.length) return null
  const params: Record<string, string> = {}
  for (const [index, part] of patternParts.entries()) {
    const actual = pathParts[index]
    if (part.startsWith(':')) params[part.slice(1)] = decodeURIComponent(actual)
    else if (part !== actual) return null
  }
  return params
}

export const APP_NAME = 'GoGdańsk'

/** Tytuł karty przeglądarki dla ścieżki: czytniki ekranu ogłaszają go po zmianie strony, a karty się odróżniają. */
export function pageTitle(path: string): string {
  const page =
    path === '/'
      ? null
      : path === '/trasy'
        ? 'Moje trasy'
        : path === '/trasy/nowa'
          ? 'Nowa trasa'
          : matchRoute(path, '/trasy/:id/edytuj')
            ? 'Edycja trasy'
            : matchRoute(path, '/trasy/:id')
              ? 'Trasa'
              : 'Nie znaleziono'
  return page ? `${page} · ${APP_NAME}` : APP_NAME
}

function currentPath(): string {
  return window.location.hash.replace(/^#/, '') || '/'
}

/** Prosty router oparty na adresie po `#`, bez zależności zewnętrznych. */
export function useHashRoute(): { path: string; navigate: (to: string) => void } {
  const [path, setPath] = useState(currentPath)
  useEffect(() => {
    const onChange = () => setPath(currentPath())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  const navigate = useCallback((to: string) => {
    window.location.hash = to
  }, [])
  return { path, navigate }
}
