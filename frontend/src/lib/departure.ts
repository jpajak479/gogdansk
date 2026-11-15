export interface DepartureChoice {
  mode: 'now' | 'in15' | 'custom'
  custom: string
}

export const NOW: DepartureChoice = { mode: 'now', custom: '' }

/** Zamienia wybór na parametr API: brak = „teraz” według zegara serwera. */
export function resolveDepartAt(
  choice: DepartureChoice,
  nowMs: number = Date.now(),
): string | undefined {
  if (choice.mode === 'in15') return new Date(nowMs + 15 * 60_000).toISOString()
  if (choice.mode === 'custom' && choice.custom) return choice.custom
  return undefined
}
