import type { Source, Variant, VariantLabel } from '../api/types'

export const LABEL_TEXT: Record<VariantLabel, string> = {
  baseline: 'Najbliższy odjazd',
  earliest_arrival: 'Najwcześniej na miejscu',
  fewest_transfers: 'Najmniej przesiadek',
  leave_later: 'Wyjdź później, dojedziesz tak samo',
  preferred: 'Twoja preferencja',
}

export const SOURCE_TEXT: Record<Source, { short: string; title: string }> = {
  scheduled: { short: 'rozkład', title: 'Godzina z rozkładu jazdy' },
  realtime: { short: 'na żywo', title: 'Godzina z danych na żywo ZTM (pomiar)' },
  estimated: { short: 'prognoza', title: 'Szacunek aplikacji, nie pomiar' },
  user_rule: { short: 'Twoja reguła', title: 'Czas skorygowany Twoją regułą' },
}

export function findBaseline(variants: Variant[]): Variant | undefined {
  return variants.find((v) => v.labels.includes('baseline'))
}

export function hasMissedTransfer(variant: Variant): boolean {
  return variant.legs.some((leg) => leg.type === 'ride' && leg.transfer_missed)
}

/**
 * Wariant do pokazania w banerze „Kiedy wyjść”: najpierw ten, z którego opłaca się wyjść później.
 * Warianty z zerwaną przesiadką (po opóźnieniach) nie są polecane, dopóki jest jakikolwiek wykonalny.
 */
export function pickRecommended(variants: Variant[]): Variant | undefined {
  const usable = variants.filter((v) => !hasMissedTransfer(v))
  const pool = usable.length > 0 ? usable : variants
  return (
    pool.find((v) => v.labels.includes('leave_later')) ??
    pool.find((v) => v.labels.includes('earliest_arrival')) ??
    pool[0]
  )
}

export function transfersText(count: number): string {
  if (count === 0) return 'bez przesiadek'
  if (count === 1) return '1 przesiadka'
  return `${count} przesiadki`
}
