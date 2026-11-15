import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Place } from '../api/types'
import { ApiError } from '../api/client'
import { apiError, journeys, mockFetch, variant } from '../test/api'
import type { RideLeg, WalkLeg } from '../api/types'
import { JourneysView } from './JourneysView'
import { LineBadge } from './LineBadge'
import { PlaceField } from './PlaceField'
import { EmptyState, ErrorMessage } from './StateViews'
import { ErrorBoundary } from './ErrorBoundary'
import { TimeControl } from './TimeControl'
import { VariantCard } from './VariantCard'
import { NOW } from '../lib/departure'
import type { DepartureChoice } from '../lib/departure'

afterEach(() => vi.unstubAllGlobals())

const ready = (data: ReturnType<typeof journeys>) => ({
  data,
  error: null,
  loading: false,
  reload: vi.fn(),
})

describe('LineBadge', () => {
  it('names the vehicle kind for assistive technology', () => {
    render(
      <>
        <LineBadge line="6" kind="tram" />
        <LineBadge line="122" kind="bus" />
      </>,
    )

    expect(screen.getByLabelText('Tramwaj 6')).toHaveClass('line--tram')
    expect(screen.getByLabelText('Autobus 122')).toHaveClass('line--bus')
  })
})

describe('state views', () => {
  it('shows the error and retries on request', async () => {
    const retry = vi.fn()
    render(<ErrorMessage error={new ApiError(500, 'x', 'Coś poszło nie tak')} onRetry={retry} />)

    expect(screen.getByRole('alert')).toHaveTextContent('Coś poszło nie tak')
    await userEvent.click(screen.getByRole('button', { name: 'Spróbuj ponownie' }))

    expect(retry).toHaveBeenCalledOnce()
  })

  it('omits the retry button when there is nothing to retry', () => {
    render(<ErrorMessage error={new ApiError(500, 'x', 'Błąd')} />)

    expect(screen.queryByRole('button')).toBeNull()
  })

  it('renders an empty state with its children', () => {
    render(
      <EmptyState title="Pusto">
        <p>Dodaj coś</p>
      </EmptyState>,
    )

    expect(screen.getByRole('heading', { name: 'Pusto' })).toBeInTheDocument()
    expect(screen.getByText('Dodaj coś')).toBeInTheDocument()
  })
})

describe('VariantCard', () => {
  it('starts collapsed and expands to show the legs', async () => {
    render(<VariantCard variant={variant()} />)
    const toggle = screen.getByRole('button', { expanded: false })

    expect(screen.getByText(/w kierunku Łostowice/)).not.toBeVisible()
    await userEvent.click(toggle)

    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText(/w kierunku Łostowice/)).toBeVisible()
    expect(screen.getByText(/Pieszo ok. 4 min do przystanku Wrzeszcz PKP 05/)).toBeVisible()
  })

  it('shows times in Warsaw time, duration, transfers and labels', () => {
    render(<VariantCard variant={variant({ labels: ['earliest_arrival', 'fewest_transfers'] })} />)

    const summary = within(screen.getByRole('button', { expanded: false }))
    expect(summary.getByText('07:42')).toBeInTheDocument()
    expect(summary.getByText('08:21')).toBeInTheDocument()
    expect(screen.getByText('39 min')).toBeInTheDocument()
    expect(screen.getByText(/bez przesiadek · pieszo ok. 4 min/)).toBeInTheDocument()
    expect(screen.getByText('Najwcześniej na miejscu')).toBeInTheDocument()
    expect(screen.getByText('Najmniej przesiadek')).toBeInTheDocument()
  })

  it('explains how much later one can leave compared to the baseline', () => {
    const baseline = variant({ labels: ['baseline'] })
    const later = variant({ leave_at: '2026-11-13T07:55:00+01:00', labels: ['leave_later'] })

    render(<VariantCard variant={later} baseline={baseline} />)

    expect(screen.getByText(/13 min później niż przy najbliższym odjeździe/)).toBeInTheDocument()
  })

  it('does not compare a variant with itself', () => {
    const only = variant({ labels: ['baseline', 'leave_later'] })

    render(<VariantCard variant={only} baseline={only} />)

    expect(screen.queryByText(/min później/)).toBeNull()
  })

  it('shows live source, delay and transfer risk on a ride', () => {
    const base = variant()
    const ride = {
      ...(base.legs[1] as RideLeg),
      source: 'realtime' as const,
      arrival_source: 'estimated' as const,
      delay_seconds: 300,
      transfer_at_risk: true,
    }
    const delayed = variant({ legs: [base.legs[0], ride] })

    render(<VariantCard variant={delayed} defaultOpen />)

    expect(screen.getByText('na żywo')).toBeInTheDocument()
    expect(screen.getByText('prognoza')).toBeInTheDocument() // przyjazd to prognoza, nie pomiar
    expect(screen.getAllByText('+5 min').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText(/Przesiadka zagrożona/)).toBeInTheDocument()
  })

  it('omits a +0 min delay chip when live delay is under half a minute', () => {
    const base = variant()
    const ride = {
      ...(base.legs[1] as RideLeg),
      source: 'realtime' as const,
      delay_seconds: 18,
    }
    render(<VariantCard variant={variant({ legs: [base.legs[0], ride] })} defaultOpen />)

    expect(screen.getByText('na żywo')).toBeInTheDocument()
    expect(screen.queryByText('+0 min')).toBeNull()
  })

  it('says clearly when a delay breaks a transfer', () => {
    const base = variant()
    const ride = { ...(base.legs[1] as RideLeg), transfer_missed: true }

    render(<VariantCard variant={variant({ legs: [base.legs[0], ride] })} defaultOpen />)

    expect(screen.getByText('Przesiadka zerwana')).toBeInTheDocument()
    expect(screen.getByText(/ten wariant jest niewykonalny/)).toBeInTheDocument()
  })

  it('describes the final walk as going to the destination', () => {
    const walk = {
      type: 'walk' as const,
      from_name: 'Politechnika 01',
      to_name: null,
      minutes: 3,
      seconds: 180,
      estimated: true as const,
    }
    const base = variant()

    render(<VariantCard variant={variant({ legs: [...base.legs, walk] })} defaultOpen />)

    expect(screen.getByText(/Pieszo ok. 3 min do celu/)).toBeInTheDocument()
  })

  it('shows whether a walk segment was estimated along streets or in a straight line', () => {
    const base = variant()
    const [firstWalk, ride] = base.legs
    const streetWalk = { ...(firstWalk as WalkLeg), method: 'streets' as const }
    const fallbackWalk = {
      type: 'walk' as const,
      from_name: 'Politechnika 01',
      to_name: null,
      minutes: 3,
      seconds: 180,
      estimated: true as const,
      method: 'straight_line' as const,
    }

    render(
      <VariantCard variant={variant({ legs: [streetWalk, ride, fallbackWalk] })} defaultOpen />,
    )

    expect(screen.getByText('(szacunek po ulicach)')).toBeInTheDocument()
    expect(screen.getByText('(szacunek w linii prostej)')).toBeInTheDocument()
  })
})

describe('VariantCard: rules and explanations', () => {
  it('marks a time changed by your rule and lists the notes and the explanation', async () => {
    const base = variant().legs[1] as RideLeg
    const ruled = variant({
      legs: [{ ...base, source: 'scheduled', arrival_source: 'user_rule', rule_minutes: 15 }],
      notes: ['Linia 6: +15 min wg Twojej reguły'],
      explanation: ['Bez przesiadek.', 'Najwcześniej na miejscu.'],
    })

    render(<VariantCard variant={ruled} defaultOpen />)

    expect(screen.getByText('Twoja reguła')).toHaveAttribute(
      'title',
      'Czas skorygowany Twoją regułą',
    )
    const notes = screen.getByRole('list', { name: 'Twoje reguły w tym wariancie' })
    expect(within(notes).getByText(/\+15 min wg Twojej reguły/)).toBeInTheDocument()
    const why = screen.getByRole('list', { name: 'Dlaczego ten wariant' })
    expect(within(why).getAllByRole('listitem')).toHaveLength(2)
  })

  it('shows the rule chip also when the arrival is a live estimate', () => {
    const base = variant().legs[1] as RideLeg
    const both = variant({
      legs: [{ ...base, source: 'realtime', arrival_source: 'estimated', rule_minutes: 5 }],
    })

    render(<VariantCard variant={both} defaultOpen />)

    expect(screen.getByText('prognoza')).toBeInTheDocument()
    expect(screen.getByText('Twoja reguła')).toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Dlaczego ten wariant' })).toBeNull()
  })
})

describe('JourneysView', () => {
  it('explains when your rules could not be fully applied', () => {
    const state = {
      data: journeys([variant()], { rules_note: 'Każdy wariant zawiera linię, której unikasz.' }),
      error: null,
      loading: false,
      reload: () => undefined,
    }

    render(<JourneysView state={state} />)

    expect(screen.getByRole('status')).toHaveTextContent(
      'Każdy wariant zawiera linię, której unikasz.',
    )
  })

  it('shows a skeleton while loading the first time', () => {
    render(<JourneysView state={{ data: null, error: null, loading: true, reload: vi.fn() }} />)

    expect(screen.getByRole('status', { name: 'Ładowanie' })).toBeInTheDocument()
  })

  it('shows the error with a retry', async () => {
    const reload = vi.fn()
    render(
      <JourneysView
        state={{
          data: null,
          error: new ApiError(422, 'x', 'Poza rozkładem'),
          loading: false,
          reload,
        }}
      />,
    )

    await userEvent.click(screen.getByRole('button', { name: 'Spróbuj ponownie' }))

    expect(screen.getByRole('alert')).toHaveTextContent('Poza rozkładem')
    expect(reload).toHaveBeenCalled()
  })

  it('renders nothing before any request', () => {
    const { container } = render(
      <JourneysView state={{ data: null, error: null, loading: false, reload: vi.fn() }} />,
    )

    expect(container).toBeEmptyDOMElement()
  })

  it('recommends the "leave later" variant in the banner and keeps it open', () => {
    const baseline = variant({ labels: ['baseline'] })
    const later = variant({
      leave_at: '2026-11-13T07:55:00+01:00',
      labels: ['leave_later', 'earliest_arrival'],
    })

    render(<JourneysView state={ready(journeys([baseline, later]))} />)

    const banner = screen.getByRole('region', { name: 'Kiedy wyjść' })
    expect(banner).toHaveTextContent('Wyjdź o 07:55')
    expect(banner).toHaveTextContent('Dojedziesz o 08:21')
    expect(screen.getByText('Wyjdź później, dojedziesz tak samo')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { expanded: true })).toHaveLength(1)
  })

  it('explains an empty result and mentions walking when it is reasonable', () => {
    render(<JourneysView state={ready(journeys([], { walk_only_minutes: 12 }))} />)

    expect(screen.getByRole('heading', { name: /Brak połączeń/ })).toBeInTheDocument()
    expect(screen.getByText(/Pieszo ok. 12 min/)).toBeInTheDocument()
  })

  it('skips the walking hint when there is none', () => {
    render(<JourneysView state={ready(journeys([]))} />)

    expect(screen.queryByText(/Pieszo ok/)).toBeNull()
  })

  it('shows the data source note and the walking alternative next to variants', () => {
    render(<JourneysView state={ready(journeys([variant()], { walk_only_minutes: 25 }))} />)

    expect(screen.getByText(/Czasy rozkładowe/)).toBeInTheDocument()
    expect(screen.getByText(/Pieszo prosto do celu: ok. 25 min/)).toBeInTheDocument()
  })

  it('omits the source note when the API sends none', () => {
    render(<JourneysView state={ready(journeys([variant()], { live_note: null }))} />)

    expect(screen.queryByText(/Czasy rozkładowe/)).toBeNull()
  })
})

describe('TimeControl', () => {
  function Harness({ onChange }: { onChange: (v: DepartureChoice) => void }) {
    const [value, setValue] = useState<DepartureChoice>(NOW)
    return (
      <TimeControl
        value={value}
        onChange={(next) => {
          setValue(next)
          onChange(next)
        }}
      />
    )
  }

  it('offers now, in 15 minutes and a custom time', async () => {
    const onChange = vi.fn()
    render(<Harness onChange={onChange} />)

    expect(screen.getByRole('radio', { name: 'Teraz' })).toBeChecked()
    await userEvent.click(screen.getByRole('radio', { name: 'Za 15 min' }))

    expect(onChange).toHaveBeenLastCalledWith({ mode: 'in15', custom: '' })
    expect(screen.queryByLabelText(/Data i godzina/)).toBeNull()
  })

  it('shows a prefilled date picker for a custom time', async () => {
    const onChange = vi.fn()
    render(<Harness onChange={onChange} />)

    await userEvent.click(screen.getByRole('radio', { name: 'Wybierz godzinę' }))

    const input = screen.getByLabelText(/Data i godzina/)
    expect((input as HTMLInputElement).value).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/)
    await userEvent.clear(input)
    await userEvent.type(input, '2026-11-16T08:30')

    expect(onChange).toHaveBeenLastCalledWith({ mode: 'custom', custom: '2026-11-16T08:30' })
  })

  it('keeps an already chosen custom time when switching back to custom', async () => {
    const onChange = vi.fn()
    render(<TimeControl value={{ mode: 'now', custom: '2026-11-16T08:30' }} onChange={onChange} />)

    await userEvent.click(screen.getByRole('radio', { name: 'Wybierz godzinę' }))

    expect(onChange).toHaveBeenCalledWith({ mode: 'custom', custom: '2026-11-16T08:30' })
  })
})

describe('PlaceField', () => {
  const stops = {
    places: [
      { label: 'Wrzeszcz PKP', subtitle: 'Przystanek ZTM', lat: 54.381, lon: 18.604, kind: 'stop' },
      { label: 'Wrzeszcz Ratusz', subtitle: 'Przystanek ZTM', lat: 54.38, lon: 18.6, kind: 'stop' },
      {
        label: 'Galeria Bałtycka',
        subtitle: 'Aleja Grunwaldzka, Wrzeszcz Górny',
        lat: 54.3826,
        lon: 18.6007,
        kind: 'place',
      },
    ],
    geocoder_available: true,
  }

  function Harness({
    initial = null,
    ...props
  }: {
    initial?: Place | null
    error?: string
    allowLocation?: boolean
  }) {
    const [value, setValue] = useState<Place | null>(initial)
    return (
      <>
        <PlaceField label="Skąd" value={value} onChange={setValue} debounceMs={0} {...props} />
        <output data-testid="chosen">{value ? `${value.label}|${value.lat}` : 'brak'}</output>
      </>
    )
  }

  it('suggests stops while typing and selects one with the mouse', async () => {
    const fetchMock = mockFetch(() => ({ body: stops }))
    render(<Harness />)

    await userEvent.type(screen.getByRole('combobox', { name: 'Skąd' }), 'wrz')
    await userEvent.click(await screen.findByRole('option', { name: /Wrzeszcz PKP/ }))

    expect(screen.getByTestId('chosen')).toHaveTextContent('Wrzeszcz PKP|54.381')
    expect(screen.getByRole('combobox')).toHaveValue('Wrzeszcz PKP')
    expect(screen.queryByRole('listbox')).toBeNull()
    expect(new URL(String(fetchMock.mock.calls[0][0])).searchParams.get('q')).toBe('wr')
  })

  it('supports the keyboard: arrows, Enter and Escape', async () => {
    mockFetch(() => ({ body: stops }))
    render(<Harness />)
    const input = screen.getByRole('combobox')

    await userEvent.type(input, 'wrz')
    await screen.findByRole('listbox')
    await userEvent.keyboard('{ArrowDown}{ArrowDown}')
    expect(input).toHaveAttribute('aria-activedescendant', expect.stringContaining('-opt-1'))
    await userEvent.keyboard('{ArrowUp}{ArrowUp}') // z drugiej pozycji w górę dwa razy: zawinięcie na ostatnią
    expect(input).toHaveAttribute('aria-activedescendant', expect.stringContaining('-opt-2'))
    await userEvent.keyboard('{ArrowDown}{Enter}')

    expect(screen.getByTestId('chosen')).toHaveTextContent('Wrzeszcz PKP')
  })

  it('closes the list with Escape', async () => {
    mockFetch(() => ({ body: stops }))
    render(<Harness />)

    await userEvent.type(screen.getByRole('combobox'), 'wrz')
    await screen.findByRole('listbox')
    await userEvent.keyboard('{Escape}')

    expect(screen.queryByRole('listbox')).toBeNull()
  })

  it('does not search for fewer than two characters', async () => {
    const fetchMock = mockFetch(() => ({ body: stops }))
    render(<Harness />)

    await userEvent.type(screen.getByRole('combobox'), 'w')

    expect(fetchMock).not.toHaveBeenCalled()
    expect(screen.queryByRole('listbox')).toBeNull()
  })

  it('forgets the chosen place when the text is edited', async () => {
    mockFetch(() => ({ body: stops }))
    render(<Harness initial={{ label: 'Wrzeszcz PKP', lat: 54.381, lon: 18.604 }} />)

    await userEvent.type(screen.getByRole('combobox'), 'X')

    expect(screen.getByTestId('chosen')).toHaveTextContent('brak')
    expect(screen.getByRole('combobox')).toHaveValue('Wrzeszcz PKPX')
  })

  it('clears the displayed text without searching when value is reset to null externally', async () => {
    const fetchMock = mockFetch(() => ({ body: stops }))
    const initial = { label: 'Wrzeszcz PKP', lat: 54.381, lon: 18.604 }

    function ResetHarness() {
      const [value, setValue] = useState<Place | null>(initial)
      return (
        <>
          <PlaceField label="Skąd" value={value} onChange={setValue} debounceMs={0} />
          <button type="button" onClick={() => setValue(null)}>
            Wyczyść
          </button>
        </>
      )
    }

    render(<ResetHarness />)
    expect(screen.getByRole('combobox')).toHaveValue('Wrzeszcz PKP')

    await userEvent.click(screen.getByRole('button', { name: 'Wyczyść' }))

    expect(screen.getByRole('combobox')).toHaveValue('')
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('says that only stops are suggested while the address search is down', async () => {
    mockFetch(() => ({ body: { ...stops, geocoder_available: false } }))
    render(<Harness />)

    await userEvent.type(screen.getByRole('combobox'), 'wrz')

    expect(await screen.findByText(/podpowiadam tylko przystanki/)).toHaveAttribute(
      'role',
      'status',
    )
    expect(screen.getByRole('listbox')).toBeInTheDocument()
  })

  it('ignores failed searches and shows no suggestions', async () => {
    mockFetch(() => apiError(503, 'timetable_unavailable', 'Brak bazy'))
    render(<Harness />)

    await userEvent.type(screen.getByRole('combobox'), 'wrz')

    await new Promise((resolve) => setTimeout(resolve, 30))
    expect(screen.queryByRole('listbox')).toBeNull()
  })

  it('links the error message to the field', () => {
    render(<Harness error="Wybierz przystanek startowy z podpowiedzi." />)

    const input = screen.getByRole('combobox')
    expect(input).toBeInvalid()
    expect(input).toHaveAccessibleDescription(/Wybierz przystanek startowy/)
  })

  it('uses the browser location when allowed', async () => {
    const getCurrentPosition = vi.fn((success: PositionCallback) =>
      success({ coords: { latitude: 54.35, longitude: 18.64 } } as GeolocationPosition),
    )
    vi.stubGlobal('navigator', { geolocation: { getCurrentPosition } })
    render(<Harness allowLocation />)

    await userEvent.click(screen.getByRole('button', { name: 'Użyj mojej lokalizacji' }))

    expect(screen.getByTestId('chosen')).toHaveTextContent('Moja lokalizacja|54.35')
  })

  it('does not use a location outside the ZTM Gdańsk area', async () => {
    const getCurrentPosition = vi.fn((success: PositionCallback) =>
      success({ coords: { latitude: 52.23, longitude: 21.01 } } as GeolocationPosition),
    )
    vi.stubGlobal('navigator', { geolocation: { getCurrentPosition } })
    render(<Harness allowLocation />)

    await userEvent.click(screen.getByRole('button', { name: 'Użyj mojej lokalizacji' }))

    expect(screen.getByText(/poza obszarem ZTM Gdańsk/)).toBeInTheDocument()
    expect(screen.getByTestId('chosen')).toHaveTextContent('brak')
  })

  it('explains when location is denied or unavailable', async () => {
    vi.stubGlobal('navigator', {
      geolocation: {
        getCurrentPosition: (_: PositionCallback, fail: PositionErrorCallback) =>
          fail({} as GeolocationPositionError),
      },
    })
    const { unmount } = render(<Harness allowLocation />)
    await userEvent.click(screen.getByRole('button', { name: 'Użyj mojej lokalizacji' }))
    expect(screen.getByText(/Nie udało się ustalić lokalizacji/)).toBeInTheDocument()
    unmount()

    vi.stubGlobal('navigator', {})
    render(<Harness allowLocation />)
    await userEvent.click(screen.getByRole('button', { name: 'Użyj mojej lokalizacji' }))
    expect(screen.getByText(/nie udostępnia lokalizacji/)).toBeInTheDocument()
  })

  it('does not offer location unless asked to', () => {
    render(<Harness />)

    expect(screen.queryByRole('button', { name: /lokalizacji/ })).toBeNull()
  })
})

describe('ErrorBoundary', () => {
  function Broken(): never {
    throw new Error('awaria widoku')
  }

  it('shows a message with a way out instead of a blank page', () => {
    const quiet = vi.spyOn(console, 'error').mockImplementation(() => undefined)
    render(
      <ErrorBoundary>
        <Broken />
      </ErrorBoundary>,
    )
    quiet.mockRestore()

    expect(screen.getByRole('alert')).toHaveTextContent('Coś poszło nie tak')
    expect(screen.getByRole('button', { name: 'Odśwież stronę' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Mapa' })).toHaveAttribute('href', '#/')
  })

  it('renders children when nothing fails', () => {
    render(
      <ErrorBoundary>
        <p>Działa</p>
      </ErrorBoundary>,
    )

    expect(screen.getByText('Działa')).toBeInTheDocument()
  })
})

describe('VariantCard Grafit layout', () => {
  it('renders endpoint summary, delay chip, multimodal walk steps, and proportional fusion bar', () => {
    const base = variant()
    const busLeg: RideLeg = {
      ...(base.legs[1] as RideLeg),
      kind: 'bus',
      line: '175',
      delay_seconds: 180,
      board: { id: 10, name: 'Siedlce 01', lat: 54.35, lon: 18.61 },
      alight: { id: 11, name: 'Dworzec Główny 02', lat: 54.355, lon: 18.644 },
    }
    const transferWalk = {
      type: 'walk' as const,
      from_name: 'Dworzec Główny 02',
      to_name: 'Dworzec Główny 05',
      minutes: 2,
      seconds: 120,
      estimated: true as const,
    }
    const tramLeg = base.legs[1] as RideLeg

    const { container, rerender } = render(
      <VariantCard variant={variant({ transfers: 1, legs: [busLeg, transferWalk, tramLeg] })} />,
    )

    expect(container.querySelector('.variant__lines--multimodal')).toBeInTheDocument()
    expect(container.querySelector('.transit-step--walk')).toHaveTextContent('2 min')
    expect(container.querySelectorAll('.fusion-bar__seg')).toHaveLength(3)
    expect(screen.getByText('Siedlce 01 → Politechnika 01')).toBeInTheDocument()
    expect(screen.getAllByText('+3 min').length).toBeGreaterThanOrEqual(2)

    rerender(<VariantCard variant={variant()} />)
    expect(container.querySelector('.transit-step--walk')).toHaveTextContent('4 min')
    expect(container.querySelectorAll('.fusion-bar__seg')).toHaveLength(2)
  })
})
