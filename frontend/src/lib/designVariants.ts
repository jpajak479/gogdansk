import { createContext, createElement, useCallback, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'

export type DesignVariantId = 'v8' | 'krem' | 'szalwia'

export interface DesignVariant {
  id: DesignVariantId
  label: string
  description: string
}

export const DEFAULT_DESIGN_VARIANT: DesignVariantId = 'szalwia'
export const DESIGN_STORAGE_KEY = 'gogdansk:design-variant'

export const DESIGN_VARIANTS: readonly DesignVariant[] = [
  {
    id: 'v8',
    label: 'Grafit',
    description: 'Grafitowy nagłówek, stalowy granat autobusów i pomarańczowy akcent',
  },
  {
    id: 'krem',
    label: 'Krem',
    description: 'Ciepły krem i espresso brąz',
  },
  {
    id: 'szalwia',
    label: 'Szałwia',
    description: 'Szałwiowa zieleń, złamana biel i głęboka zieleń',
  },
] as const

const VALID_VARIANTS = new Set<string>(DESIGN_VARIANTS.map((variant) => variant.id))

export function isDesignVariantId(value: string | null | undefined): value is DesignVariantId {
  return typeof value === 'string' && VALID_VARIANTS.has(value)
}

function readStoredVariant(): DesignVariantId | null {
  try {
    const raw = window.localStorage.getItem(DESIGN_STORAGE_KEY)
    return isDesignVariantId(raw) ? raw : null
  } catch {
    return null
  }
}

function persistVariant(variant: DesignVariantId) {
  try {
    window.localStorage.setItem(DESIGN_STORAGE_KEY, variant)
  } catch {
    // Tryb prywatny albo ograniczone storage nie powinny blokować działania UI.
  }
}

export function resolveInitialDesignVariant(): DesignVariantId {
  if (typeof window === 'undefined') return DEFAULT_DESIGN_VARIANT
  const params = new URLSearchParams(window.location.search)
  const fromQuery = params.get('design')
  if (isDesignVariantId(fromQuery)) {
    persistVariant(fromQuery)
    return fromQuery
  }
  return readStoredVariant() ?? DEFAULT_DESIGN_VARIANT
}

export function applyDesignVariant(variant: DesignVariantId) {
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.design = variant
  }
}

export function initDesignVariant(): DesignVariantId {
  const variant = resolveInitialDesignVariant()
  applyDesignVariant(variant)
  return variant
}

export function useDesignVariant(): readonly [DesignVariantId, (next: DesignVariantId) => void] {
  const [variant, setVariantState] = useState<DesignVariantId>(() => resolveInitialDesignVariant())

  useEffect(() => {
    applyDesignVariant(variant)
  }, [variant])

  const setVariant = useCallback((next: DesignVariantId) => {
    setVariantState(next)
    applyDesignVariant(next)
    persistVariant(next)
    if (typeof window !== 'undefined') {
      const url = new URL(window.location.href)
      if (url.searchParams.has('design')) {
        url.searchParams.set('design', next)
        window.history.replaceState(null, '', url.pathname + url.search + url.hash)
      }
    }
  }, [])

  return [variant, setVariant] as const
}

interface DesignVariantContextValue {
  variant: DesignVariantId
  setVariant: (next: DesignVariantId) => void
}

const DesignVariantContext = createContext<DesignVariantContextValue | null>(null)

export function DesignVariantProvider({ children }: { children: ReactNode }) {
  const [variant, setVariant] = useDesignVariant()
  return createElement(DesignVariantContext.Provider, { value: { variant, setVariant } }, children)
}

export function useCurrentDesignVariant(): DesignVariantId {
  return useContext(DesignVariantContext)?.variant ?? DEFAULT_DESIGN_VARIANT
}

export function useDesignSwitcher() {
  return useContext(DesignVariantContext)
}
