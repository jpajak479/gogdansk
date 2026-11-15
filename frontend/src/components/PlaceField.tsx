import { useEffect, useId, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { api } from '../api/client'
import type { Place, PlaceHit } from '../api/types'
import { inServiceArea } from '../lib/mapGeometry'

interface Props {
  label: string
  value: Place | null
  onChange: (place: Place | null) => void
  error?: string
  allowLocation?: boolean
  /** Własna obsługa „Użyj mojej lokalizacji” (np. strona mapy, która ją też rysuje); domyślnie pole pyta samo. */
  onLocate?: () => void
  locating?: boolean
  hint?: string
  placeholder?: string
  debounceMs?: number
}

const KIND_TEXT: Record<PlaceHit['kind'], string> = {
  stop: 'Przystanek',
  place: 'Miejsce',
  address: 'Adres',
}

const MIN_QUERY = 2

function KindIcon({ kind }: { kind: PlaceHit['kind'] }) {
  if (kind === 'stop') {
    return (
      <svg
        viewBox="0 0 18 18"
        width="16"
        height="16"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <rect x="4" y="2.5" width="10" height="8" rx="2" />
        <path d="M9 10.5V16M6.5 16h5M6.5 6.5h5" />
      </svg>
    )
  }
  if (kind === 'address') {
    return (
      <svg
        viewBox="0 0 18 18"
        width="16"
        height="16"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M3 8.5 9 3.5l6 5v6.5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z" />
        <path d="M7.5 16v-4.5h3V16" />
      </svg>
    )
  }
  return (
    <svg
      viewBox="0 0 18 18"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M9 15.5s4.5-4.2 4.5-8a4.5 4.5 0 1 0-9 0c0 3.8 4.5 8 4.5 8z" />
      <circle cx="9" cy="7.5" r="1.5" />
    </svg>
  )
}

function LocateIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      width="14"
      height="14"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx="8" cy="8" r="3" />
      <path d="M8 1.5v2M8 12.5v2M1.5 8h2M12.5 8h2" />
    </svg>
  )
}

/** Pole wyboru miejsca: podpowiedzi przystanków (combobox z obsługą klawiatury) i „Moja lokalizacja”. */
export function PlaceField({
  label,
  value,
  onChange,
  error,
  allowLocation = false,
  onLocate,
  locating = false,
  hint = 'Wpisz przystanek, miejsce lub ulicę, np. Galeria Bałtycka',
  placeholder,
  debounceMs = 250,
}: Props) {
  const id = useId()
  const [text, setText] = useState(value?.label ?? '')
  const [options, setOptions] = useState<PlaceHit[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const [locationError, setLocationError] = useState<string | null>(null)
  const [placesDown, setPlacesDown] = useState(false)

  // Wartość zmieniona z zewnątrz (np. wczytana trasa albo reset) aktualizuje tekst; poprawka stanu w trakcie renderu.
  const [seenValue, setSeenValue] = useState(value)
  const [typingClear, setTypingClear] = useState(false)
  if (value !== seenValue) {
    setSeenValue(value)
    if (value) {
      setText(value.label)
      setTypingClear(false)
    } else if (typingClear) {
      setTypingClear(false)
    } else {
      setText('')
      setOpen(false)
      setOptions([])
    }
  }

  const searching = !value && text.trim().length >= MIN_QUERY

  useEffect(() => {
    if (!searching) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      api
        .searchPlaces(text.trim(), controller.signal)
        .then((found) => {
          setOptions(found.places)
          setPlacesDown(!found.geocoder_available)
          setOpen(true)
          setActive(-1)
        })
        .catch(() => setOptions([]))
    }, debounceMs)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [text, searching, debounceMs])

  const choose = (hit: PlaceHit) => {
    setTypingClear(false)
    onChange({ label: hit.label, lat: hit.lat, lon: hit.lon })
    setText(hit.label)
    setOpen(false)
    setOptions([])
  }

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown' && visible.length > 0) {
      event.preventDefault()
      setOpen(true)
      setActive((index) => (index + 1) % visible.length)
    } else if (event.key === 'ArrowUp' && visible.length > 0) {
      event.preventDefault()
      setActive((index) => (index <= 0 ? visible.length - 1 : index - 1))
    } else if (event.key === 'Enter' && open && active >= 0) {
      event.preventDefault()
      choose(visible[active])
    } else if (event.key === 'Escape') {
      setOpen(false)
    }
  }

  const locate = () => {
    setLocationError(null)
    if (onLocate) {
      onLocate()
      return
    }
    if (!navigator.geolocation) {
      setLocationError('Ta przeglądarka nie udostępnia lokalizacji.')
      return
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        // Poza obszarem ZTM Gdańsk nie ma przystanków, więc taki start dałby tylko błąd wyszukiwania.
        if (!inServiceArea(coords.latitude, coords.longitude)) {
          setLocationError(
            'Jesteś poza obszarem ZTM Gdańsk. Wpisz miejsce albo przystanek w Gdańsku.',
          )
          return
        }
        onChange({ label: 'Moja lokalizacja', lat: coords.latitude, lon: coords.longitude })
      },
      () => setLocationError('Nie udało się ustalić lokalizacji. Wpisz miejsce albo przystanek.'),
    )
  }

  const listId = `${id}-list`
  const visible = searching ? options : []
  const showList = open && visible.length > 0
  return (
    <div className="field">
      <div className="field__top">
        <label className="field__label" htmlFor={id}>
          {label}
        </label>
        {allowLocation && (
          <button
            type="button"
            className="button button--ghost button--small field__locate"
            onClick={locate}
            disabled={locating}
          >
            <LocateIcon />
            <span>{locating ? 'Ustalam lokalizację…' : 'Użyj mojej lokalizacji'}</span>
          </button>
        )}
      </div>
      <span id={`${id}-hint`} className="field__hint">
        {hint}
      </span>
      <div className="combobox">
        <input
          id={id}
          type="text"
          role="combobox"
          autoComplete="off"
          placeholder={placeholder}
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={showList && active >= 0 ? `${id}-opt-${active}` : undefined}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-hint ${id}-error` : `${id}-hint`}
          value={text}
          onChange={(event) => {
            setText(event.target.value)
            if (value) {
              setTypingClear(true)
              onChange(null)
            }
          }}
          onKeyDown={onKeyDown}
          onBlur={() => setTimeout(() => setOpen(false), 120)}
        />
        {showList && (
          <ul
            id={listId}
            role="listbox"
            className="combobox__list"
            aria-label={`Podpowiedzi: ${label}`}
          >
            {visible.map((hit, index) => (
              <li
                key={`${hit.kind}-${hit.label}-${hit.lat}-${hit.lon}`}
                id={`${id}-opt-${index}`}
                role="option"
                aria-selected={index === active}
                className={index === active ? 'is-active' : undefined}
                onMouseDown={(event) => {
                  event.preventDefault()
                  choose(hit)
                }}
              >
                <span className={`combobox__icon combobox__icon--${hit.kind}`}>
                  <KindIcon kind={hit.kind} />
                </span>
                <span className="combobox__body">
                  <span className="combobox__label">{hit.label}</span>
                  <span className="combobox__meta">
                    {KIND_TEXT[hit.kind]}
                    {hit.subtitle && hit.kind !== 'stop' ? ` · ${hit.subtitle}` : ''}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
      {searching && placesDown && (
        <p className="field__hint field__hint--warn" role="status">
          Wyszukiwarka adresów chwilowo nie działa, więc podpowiadam tylko przystanki.
        </p>
      )}
      {locationError && <p className="field__error">{locationError}</p>}
      {error && (
        <p id={`${id}-error`} className="field__error">
          <span role="img" aria-label="Błąd">
            ⚠
          </span>{' '}
          {error}
        </p>
      )}
    </div>
  )
}
