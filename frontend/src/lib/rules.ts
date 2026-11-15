import type { Rule, RuleInput, RuleKind } from '../api/types'

export const KIND_TEXT: Record<RuleKind, string> = {
  penalty: 'Dolicz czas',
  avoid: 'Unikaj linii',
  prefer: 'Preferuj linię',
}

export const DAY_NAMES = ['pn', 'wt', 'śr', 'cz', 'pt', 'sb', 'nd'] as const

/** Dni tygodnia jako tekst: kolejne dni skracamy do zakresu („pn–pt”). */
export function daysText(days: number[]): string {
  if (days.length === 0 || days.length === 7) return 'codziennie'
  const sorted = [...days].sort((a, b) => a - b)
  const runs: number[][] = []
  for (const day of sorted) {
    const last = runs.at(-1)
    if (last && day === last[last.length - 1] + 1) last.push(day)
    else runs.push([day])
  }
  return runs
    .map((run) =>
      run.length >= 3
        ? `${DAY_NAMES[run[0] - 1]}–${DAY_NAMES[run[run.length - 1] - 1]}`
        : run.map((day) => DAY_NAMES[day - 1]).join(', '),
    )
    .join(', ')
}

/** Jednozdaniowy opis reguły, np. „Linia 122: +10 min · 07:00–09:00 · pn–pt”. */
export function ruleText(
  rule: Pick<Rule, 'kind' | 'line' | 'minutes' | 'from_time' | 'to_time' | 'days'>,
): string {
  const head =
    rule.kind === 'penalty'
      ? `Linia ${rule.line}: +${rule.minutes} min`
      : rule.kind === 'avoid'
        ? `Unikaj linii ${rule.line}`
        : `Preferuj linię ${rule.line}`
  const hours = rule.from_time && rule.to_time ? ` · ${rule.from_time}–${rule.to_time}` : ''
  return `${head}${hours} · ${daysText(rule.days)}`
}

export interface RuleDraft {
  kind: RuleKind
  line: string
  minutes: string
  from_time: string
  to_time: string
  days: number[]
  note: string
}

export const EMPTY_DRAFT: RuleDraft = {
  kind: 'penalty',
  line: '',
  minutes: '10',
  from_time: '',
  to_time: '',
  days: [],
  note: '',
}

export function draftFromRule(rule: Rule): RuleDraft {
  return {
    kind: rule.kind,
    line: rule.line,
    minutes: String(rule.minutes || 10),
    from_time: rule.from_time ?? '',
    to_time: rule.to_time ?? '',
    days: rule.days,
    note: rule.note,
  }
}

export type DraftErrors = Partial<Record<'line' | 'minutes' | 'hours', string>>

/** Te same warunki co w API (`RuleIn`), żeby błąd był widoczny przy polu przed wysłaniem. */
export function validateDraft(draft: RuleDraft): DraftErrors {
  const errors: DraftErrors = {}
  if (!/^[0-9A-Za-z]{1,6}$/.test(draft.line.trim()))
    errors.line = 'Podaj numer linii, np. 122 albo N1.'
  const minutes = Number(draft.minutes)
  if (draft.kind === 'penalty' && !(Number.isInteger(minutes) && minutes >= 1 && minutes <= 60)) {
    errors.minutes = 'Kara to od 1 do 60 minut.'
  }
  if (Boolean(draft.from_time) !== Boolean(draft.to_time))
    errors.hours = 'Podaj obie godziny albo żadnej.'
  return errors
}

export function draftToInput(draft: RuleDraft): RuleInput {
  return {
    kind: draft.kind,
    line: draft.line.trim().toUpperCase(),
    minutes: draft.kind === 'penalty' ? Number(draft.minutes) : 0,
    from_time: draft.from_time || null,
    to_time: draft.to_time || null,
    days: [...draft.days].sort((a, b) => a - b),
    note: draft.note.trim(),
  }
}
