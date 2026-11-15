import { useId, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, api } from '../api/client'
import type { Rule, RuleKind } from '../api/types'
import { useAsync } from '../hooks/useAsync'
import {
  DAY_NAMES,
  EMPTY_DRAFT,
  KIND_TEXT,
  draftFromRule,
  draftToInput,
  ruleText,
  validateDraft,
} from '../lib/rules'
import type { DraftErrors, RuleDraft } from '../lib/rules'
import { ErrorMessage, Skeleton } from './StateViews'

interface Props {
  routeId: number
  /** Wywoływane po każdej zmianie reguł, żeby strona przeliczyła warianty. */
  onChange: () => void
}

/** Twoje reguły przy trasie: lista, dodawanie, zmiana i usuwanie. */
export function RulesSection({ routeId, onChange }: Props) {
  const id = useId()
  const rules = useAsync((signal) => api.listRules(routeId, signal), [routeId])
  const [draft, setDraft] = useState<RuleDraft | null>(null)
  const [editing, setEditing] = useState<number | null>(null)
  const [errors, setErrors] = useState<DraftErrors>({})
  const [submitError, setSubmitError] = useState<ApiError | null>(null)
  const [saving, setSaving] = useState(false)
  const lineRef = useRef<HTMLInputElement>(null)

  const open = (rule?: Rule) => {
    setDraft(rule ? draftFromRule(rule) : EMPTY_DRAFT)
    setEditing(rule ? rule.id : null)
    setErrors({})
    setSubmitError(null)
  }
  const close = () => {
    setDraft(null)
    setEditing(null)
  }
  const changed = () => {
    rules.reload()
    onChange()
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!draft) return
    const found = validateDraft(draft)
    setErrors(found)
    if (Object.keys(found).length > 0) {
      if (found.line) lineRef.current?.focus()
      return
    }
    setSaving(true)
    setSubmitError(null)
    const input = draftToInput(draft)
    const request =
      editing === null ? api.createRule(routeId, input) : api.updateRule(routeId, editing, input)
    request
      .then(() => {
        close()
        changed()
      })
      .catch((error: ApiError) => setSubmitError(error))
      .finally(() => setSaving(false))
  }

  const remove = (rule: Rule) => {
    api
      .deleteRule(routeId, rule.id)
      .then(changed)
      .catch((error: ApiError) => setSubmitError(error))
  }

  const set = <K extends keyof RuleDraft>(key: K, value: RuleDraft[K]) =>
    setDraft((current) => (current ? { ...current, [key]: value } : current))

  return (
    <section className="rules" aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`}>Twoje reguły</h2>
      <p className="muted">
        Twoja wiedza o trasie, np. „linia 122 rano stoi w korku, dolicz 10 minut”. Warianty są
        liczone z jej uwzględnieniem, a zmienione czasy są oznaczone jako „Twoja reguła”.
      </p>
      {rules.loading && !rules.data && <Skeleton rows={1} />}
      {rules.error && <ErrorMessage error={rules.error} onRetry={rules.reload} />}
      {rules.data && rules.data.length === 0 && !draft && (
        <p className="muted">Ta trasa nie ma jeszcze reguł.</p>
      )}
      {rules.data && rules.data.length > 0 && (
        <ul className="rule-list">
          {rules.data.map((rule) => (
            <li key={rule.id} className="rule-row">
              <span>
                {ruleText(rule)}
                {rule.note && <span className="muted"> — {rule.note}</span>}
              </span>
              <span className="rule-row__actions">
                <button
                  type="button"
                  className="button button--ghost button--small"
                  onClick={() => open(rule)}
                  aria-label={`Zmień regułę: ${ruleText(rule)}`}
                >
                  Zmień
                </button>
                <button
                  type="button"
                  className="button button--ghost button--small"
                  onClick={() => remove(rule)}
                  aria-label={`Usuń regułę: ${ruleText(rule)}`}
                >
                  Usuń
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
      {submitError && !draft && <ErrorMessage error={submitError} />}

      {draft ? (
        <form className="rule-form" onSubmit={submit} noValidate aria-label="Reguła">
          <label className="field">
            <span className="field__label">Rodzaj</span>
            <select
              value={draft.kind}
              onChange={(event) => set('kind', event.target.value as RuleKind)}
            >
              {(Object.keys(KIND_TEXT) as RuleKind[]).map((kind) => (
                <option key={kind} value={kind}>
                  {KIND_TEXT[kind]}
                </option>
              ))}
            </select>
          </label>
          <div className="field">
            <label className="field__label" htmlFor={`${id}-line`}>
              Linia
            </label>
            <input
              id={`${id}-line`}
              ref={lineRef}
              type="text"
              value={draft.line}
              required
              maxLength={6}
              autoComplete="off"
              aria-invalid={errors.line ? true : undefined}
              aria-describedby={errors.line ? `${id}-line-error` : undefined}
              onChange={(event) => set('line', event.target.value)}
            />
            {errors.line && (
              <span id={`${id}-line-error`} className="field__error">
                {errors.line}
              </span>
            )}
          </div>
          {draft.kind === 'penalty' && (
            <div className="field">
              <label className="field__label" htmlFor={`${id}-minutes`}>
                Ile minut doliczyć
              </label>
              <input
                id={`${id}-minutes`}
                type="number"
                min={1}
                max={60}
                value={draft.minutes}
                aria-invalid={errors.minutes ? true : undefined}
                aria-describedby={errors.minutes ? `${id}-minutes-error` : undefined}
                onChange={(event) => set('minutes', event.target.value)}
              />
              {errors.minutes && (
                <span id={`${id}-minutes-error`} className="field__error">
                  {errors.minutes}
                </span>
              )}
            </div>
          )}
          <fieldset className="rule-form__group">
            <legend>Godziny (opcjonalnie)</legend>
            <label className="field">
              <span className="field__label">Od</span>
              <input
                type="time"
                value={draft.from_time}
                aria-describedby={errors.hours ? `${id}-hours-error` : undefined}
                onChange={(event) => set('from_time', event.target.value)}
              />
            </label>
            <label className="field">
              <span className="field__label">Do</span>
              <input
                type="time"
                value={draft.to_time}
                aria-describedby={errors.hours ? `${id}-hours-error` : undefined}
                onChange={(event) => set('to_time', event.target.value)}
              />
            </label>
            {errors.hours && (
              <span id={`${id}-hours-error`} className="field__error">
                {errors.hours}
              </span>
            )}
          </fieldset>
          <fieldset className="rule-form__group">
            <legend>Dni (brak zaznaczenia = codziennie)</legend>
            {DAY_NAMES.map((name, index) => {
              const day = index + 1
              return (
                <label key={name} className="day-toggle">
                  <input
                    type="checkbox"
                    checked={draft.days.includes(day)}
                    onChange={(event) =>
                      set(
                        'days',
                        event.target.checked
                          ? [...draft.days, day]
                          : draft.days.filter((value) => value !== day),
                      )
                    }
                  />
                  {name}
                </label>
              )
            })}
          </fieldset>
          <label className="field">
            <span className="field__label">Notatka (opcjonalnie)</span>
            <input
              type="text"
              value={draft.note}
              maxLength={120}
              onChange={(event) => set('note', event.target.value)}
            />
          </label>
          {submitError && <ErrorMessage error={submitError} />}
          <div className="actions">
            <button type="submit" className="button" disabled={saving}>
              {editing === null ? 'Dodaj regułę' : 'Zapisz regułę'}
            </button>
            <button type="button" className="button button--ghost" onClick={close}>
              Anuluj
            </button>
          </div>
        </form>
      ) : (
        <button type="button" className="button button--ghost" onClick={() => open()}>
          Nowa reguła
        </button>
      )}
    </section>
  )
}
