import { useId } from 'react'
import type { DepartureChoice } from '../lib/departure'
import { toLocalInputValue } from '../lib/time'

interface Props {
  value: DepartureChoice
  onChange: (value: DepartureChoice) => void
}

const OPTIONS: { mode: DepartureChoice['mode']; label: string }[] = [
  { mode: 'now', label: 'Teraz' },
  { mode: 'in15', label: 'Za 15 min' },
  { mode: 'custom', label: 'Wybierz godzinę' },
]

export function TimeControl({ value, onChange }: Props) {
  const name = useId()
  return (
    <fieldset className="time-control">
      <legend>Kiedy wychodzisz?</legend>
      <div className="segmented">
        {OPTIONS.map((option) => (
          <label key={option.mode} className="segmented__item">
            <input
              type="radio"
              name={name}
              checked={value.mode === option.mode}
              onChange={() =>
                onChange({
                  mode: option.mode,
                  custom:
                    option.mode === 'custom' && !value.custom
                      ? toLocalInputValue(new Date())
                      : value.custom,
                })
              }
            />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
      {value.mode === 'custom' && (
        <label className="field">
          <span className="field__label">Data i godzina (czas lokalny)</span>
          <input
            type="datetime-local"
            value={value.custom}
            onChange={(event) => onChange({ mode: 'custom', custom: event.target.value })}
          />
        </label>
      )}
    </fieldset>
  )
}
