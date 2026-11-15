import { useEffect, useState } from 'react'
import type { RefObject } from 'react'

/**
 * Czy element jest (albo był) blisko widocznej części ekranu. Raz widoczny zostaje „widoczny”, więc nadaje się
 * do odkładania kosztownej pracy, np. zapytań dla wierszy długiej listy. Bez `IntersectionObserver` od razu `true`.
 */
export function useVisible<T extends Element>(
  ref: RefObject<T | null>,
  rootMargin = '200px',
): boolean {
  const [visible, setVisible] = useState(() => typeof IntersectionObserver === 'undefined')

  useEffect(() => {
    const element = ref.current
    if (visible || !element) return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisible(true)
          observer.disconnect()
        }
      },
      { rootMargin },
    )
    observer.observe(element)
    return () => observer.disconnect()
  }, [ref, rootMargin, visible])

  return visible
}
