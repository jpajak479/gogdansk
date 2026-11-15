import { useState } from 'react'
import type { FormEvent } from 'react'
import type { Place } from '../api/types'
import type { DepartureChoice } from '../lib/departure'
import { SAME_PLACE_MESSAGE, SAME_VIA_MESSAGE } from '../lib/validation'
import { PlaceField } from './PlaceField'
import { TimeControl } from './TimeControl'

function SwapIcon() {
  return (
    <svg
      viewBox="0 0 20 20"
      width="18"
      height="18"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M6.5 4v12m0 0-3-3m3 3 3-3M13.5 16V4m0 0-3 3m3-3 3 3" />
    </svg>
  )
}

interface Props {
  from: Place | null
  via?: Place | null
  to: Place | null
  onFromChange: (place: Place | null) => void
  onViaChange?: (place: Place | null) => void
  onToChange: (place: Place | null) => void
  onLocate: () => void
  locating: boolean
  onSwap: () => void
  choice: DepartureChoice
  onChoiceChange: (choice: DepartureChoice) => void
  sameStartEnd: boolean
  sameVia?: boolean
  outside: boolean
  compactHints?: boolean
}

export function PlannerForm({
  from,
  via = null,
  to,
  onFromChange,
  onViaChange,
  onToChange,
  onLocate,
  locating,
  onSwap,
  choice,
  onChoiceChange,
  sameStartEnd,
  sameVia = false,
  outside,
  compactHints = false,
}: Props) {
  const [viaOpen, setViaOpen] = useState(Boolean(via))
  const showVia = Boolean(onViaChange) && (viaOpen || Boolean(via))
  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
  }

  return (
    <>
      <form className="planner__form" onSubmit={handleSubmit} noValidate>
        <div className="composer">
          <div className="composer__track" aria-hidden="true">
            <span className="composer__dot composer__dot--from" />
            <span className="composer__spine" />
            {showVia && (
              <>
                <span className="composer__dot composer__dot--via" />
                <span className="composer__spine" />
              </>
            )}
            <span className="composer__dot composer__dot--to" />
          </div>
          <div className="composer__fields">
            <PlaceField
              label="Skąd"
              value={from}
              onChange={onFromChange}
              allowLocation
              onLocate={onLocate}
              locating={locating}
              hint={compactHints ? 'Przystanek lub ulica' : 'Wpisz miejsce, ulicę lub przystanek'}
              placeholder={compactHints ? 'Przystanek lub ulica' : undefined}
            />
            {showVia && onViaChange && (
              <div className="composer__via-row">
                <PlaceField
                  label="Przez"
                  value={via}
                  onChange={onViaChange}
                  hint={
                    compactHints
                      ? 'Przystanek lub miejsce po drodze'
                      : 'Np. Wrzeszcz PKP lub kliknij mapę'
                  }
                  placeholder={compactHints ? 'Przystanek lub miejsce po drodze' : undefined}
                  error={sameVia ? SAME_VIA_MESSAGE : undefined}
                />
                <button
                  type="button"
                  className="button button--ghost composer__via-remove"
                  onClick={() => {
                    onViaChange(null)
                    setViaOpen(false)
                  }}
                  aria-label="Usuń punkt pośredni"
                >
                  Usuń
                </button>
              </div>
            )}
            <PlaceField
              label="Dokąd"
              value={to}
              onChange={onToChange}
              hint={
                compactHints
                  ? 'Cel podróży lub kliknij mapę'
                  : 'Np. Galeria Bałtycka, Długa 1 lub kliknij mapę'
              }
              placeholder={compactHints ? 'Cel podróży lub kliknij mapę' : undefined}
              error={sameStartEnd ? SAME_PLACE_MESSAGE : undefined}
            />
          </div>
          <button
            type="button"
            className="button button--ghost composer__swap"
            onClick={onSwap}
            aria-label="Zamień miejscami"
            title="Zamień miejscami"
          >
            <SwapIcon />
          </button>
        </div>
        {onViaChange && !showVia && (
          <div className="composer__via-trigger">
            <button
              type="button"
              className="button button--ghost composer__add-via"
              onClick={() => setViaOpen(true)}
            >
              + Dodaj punkt pośredni
            </button>
          </div>
        )}
        <TimeControl value={choice} onChange={onChoiceChange} />
      </form>
      {outside && (
        <p className="notice" role="status">
          Jesteś poza obszarem ZTM Gdańsk, więc wpisz miejsce startu w Gdańsku.
        </p>
      )}
    </>
  )
}
