import { describe, expect, it } from 'vitest'
import {
  EMPTY_DRAFT,
  daysText,
  draftFromRule,
  draftToInput,
  ruleText,
  validateDraft,
} from './rules'

const rule = {
  id: 3,
  route_id: 1,
  kind: 'penalty' as const,
  line: '122',
  minutes: 10,
  from_time: '07:00',
  to_time: '09:00',
  days: [1, 2, 3, 4, 5],
  note: 'korek na Grunwaldzkiej',
}

describe('rule texts', () => {
  it('shortens consecutive days to a range and lists the rest', () => {
    expect(daysText([])).toBe('codziennie')
    expect(daysText([1, 2, 3, 4, 5, 6, 7])).toBe('codziennie')
    expect(daysText([5, 1, 2, 3, 4])).toBe('pn–pt')
    expect(daysText([6, 7])).toBe('sb, nd')
    expect(daysText([1, 3, 4, 5, 7])).toBe('pn, śr–pt, nd')
  })

  it('describes each kind of rule in one line', () => {
    expect(ruleText(rule)).toBe('Linia 122: +10 min · 07:00–09:00 · pn–pt')
    expect(ruleText({ ...rule, kind: 'avoid', from_time: null, to_time: null, days: [] })).toBe(
      'Unikaj linii 122 · codziennie',
    )
    expect(ruleText({ ...rule, kind: 'prefer', days: [6] })).toBe(
      'Preferuj linię 122 · 07:00–09:00 · sb',
    )
  })
})

describe('rule drafts', () => {
  it('validates like the API does', () => {
    expect(validateDraft({ ...EMPTY_DRAFT, line: '122' })).toEqual({})
    expect(validateDraft({ ...EMPTY_DRAFT, line: '' }).line).toMatch(/numer linii/)
    expect(validateDraft({ ...EMPTY_DRAFT, line: '12-2' }).line).toBeDefined()
    expect(validateDraft({ ...EMPTY_DRAFT, line: '1', minutes: '0' }).minutes).toBeDefined()
    expect(validateDraft({ ...EMPTY_DRAFT, line: '1', minutes: '61' }).minutes).toBeDefined()
    expect(validateDraft({ ...EMPTY_DRAFT, line: '1', minutes: '2.5' }).minutes).toBeDefined()
    expect(validateDraft({ ...EMPTY_DRAFT, kind: 'avoid', line: '1', minutes: '' })).toEqual({})
    expect(validateDraft({ ...EMPTY_DRAFT, line: '1', from_time: '07:00' }).hours).toMatch(/obie/)
  })

  it('turns a draft into the API input and back', () => {
    const input = draftToInput({ ...draftFromRule(rule), line: ' n1 ', days: [3, 1] })
    expect(input).toEqual({
      kind: 'penalty',
      line: 'N1',
      minutes: 10,
      from_time: '07:00',
      to_time: '09:00',
      days: [1, 3],
      note: 'korek na Grunwaldzkiej',
    })
    const avoid = draftToInput({ ...EMPTY_DRAFT, kind: 'avoid', line: '6' })
    expect(avoid).toMatchObject({ minutes: 0, from_time: null, to_time: null, days: [] })
    expect(draftFromRule({ ...rule, kind: 'avoid', minutes: 0, from_time: null }).minutes).toBe(
      '10',
    )
  })
})
