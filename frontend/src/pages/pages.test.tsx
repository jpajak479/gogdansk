import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiError, journeys, mockRoutes, PLACES, ROUTE } from '../test/api'
import { RouteDetailPage } from './RouteDetailPage'
import { RouteEditorPage } from './RouteEditorPage'
import { RoutesPage } from './RoutesPage'

afterEach(() => vi.unstubAllGlobals())

const calls = (mock: ReturnType<typeof mockRoutes>, suffix: string) =>
  mock.mock.calls.filter(([url]) => new URL(String(url)).pathname.endsWith(suffix))

async function chooseStop(label: string, query: string, option: string) {
  await userEvent.type(screen.getByRole('combobox', { name: label }), query)
  await userEvent.click(await screen.findByRole('option', { name: new RegExp(option) }))
}

describe('RoutesPage', () => {
  it('lists saved routes with the best time to leave', async () => {
    mockRoutes({ 'GET /routes': { body: [ROUTE] }, 'GET /routes/1/journeys': { body: journeys() } })

    render(<RoutesPage />)

    const link = await screen.findByRole('link', { name: /Dom → Politechnika/ })
    expect(link).toHaveAttribute('href', '#/trasy/1')
    expect(await within(link).findByText(/Wyjdź o 07:42/)).toBeInTheDocument()
    expect(within(link).getByText(/Wrzeszcz PKP → Politechnika/)).toBeInTheDocument()
  })

  it('computes the time to leave only for routes that come into view', async () => {
    let reveal: (() => void) | null = null
    class FakeObserver {
      readonly callback: IntersectionObserverCallback
      constructor(callback: IntersectionObserverCallback) {
        this.callback = callback
      }
      observe() {
        reveal = () =>
          this.callback(
            [{ isIntersecting: true } as IntersectionObserverEntry],
            this as unknown as IntersectionObserver,
          )
      }
      disconnect() {}
    }
    vi.stubGlobal('IntersectionObserver', FakeObserver)
    const mock = mockRoutes({
      'GET /routes': { body: [ROUTE] },
      'GET /routes/1/journeys': { body: journeys() },
    })

    render(<RoutesPage />)
    const link = await screen.findByRole('link', { name: /Dom → Politechnika/ })
    expect(calls(mock, '/journeys')).toHaveLength(0)

    act(() => reveal?.())

    expect(await within(link).findByText(/Wyjdź o 07:42/)).toBeInTheDocument()
    expect(calls(mock, '/journeys')).toHaveLength(1)
  })

  it('invites to add the first route when there are none', async () => {
    mockRoutes({ 'GET /routes': { body: [] } })

    render(<RoutesPage />)

    expect(await screen.findByRole('heading', { name: 'Dodaj pierwszą trasę' })).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /trasę/i })[0]).toHaveAttribute(
      'href',
      '#/trasy/nowa',
    )
  })

  it('shows a list error and can retry', async () => {
    let attempts = 0
    const mock = mockRoutes({
      'GET /routes': () =>
        ++attempts === 1 ? apiError(500, 'x', 'Serwer nie działa') : { body: [] },
    })

    render(<RoutesPage />)
    await userEvent.click(await screen.findByRole('button', { name: 'Spróbuj ponownie' }))

    expect(await screen.findByRole('heading', { name: 'Dodaj pierwszą trasę' })).toBeInTheDocument()
    expect(calls(mock, '/routes')).toHaveLength(2)
  })

  it('explains a route whose journeys cannot be computed', async () => {
    mockRoutes({
      'GET /routes': { body: [ROUTE] },
      'GET /routes/1/journeys': apiError(422, 'outside_timetable', 'Poza zakresem rozkładu'),
    })

    render(<RoutesPage />)

    expect(await screen.findByText('Poza zakresem rozkładu')).toBeInTheDocument()
  })

  it('says so when there are no connections soon', async () => {
    mockRoutes({
      'GET /routes': { body: [ROUTE] },
      'GET /routes/1/journeys': { body: journeys([]) },
    })

    render(<RoutesPage />)

    expect(await screen.findByText('Brak połączeń w najbliższym czasie')).toBeInTheDocument()
  })
})

describe('RouteDetailPage', () => {
  const base = {
    'GET /routes/1': { body: ROUTE },
    'GET /routes/1/journeys': { body: journeys() },
    'GET /routes/1/rules': { body: [] },
  }

  it('recomputes the variants after a rule is removed', async () => {
    let removed = false
    const rule = {
      id: 4,
      route_id: 1,
      kind: 'avoid',
      line: 'N1',
      minutes: 0,
      from_time: null,
      to_time: null,
      days: [],
      note: '',
    }
    const mock = mockRoutes({
      ...base,
      'GET /routes/1/rules': () => ({ body: removed ? [] : [rule] }),
      'DELETE /routes/1/rules/4': () => {
        removed = true
        return { status: 204 }
      },
    })
    render(<RouteDetailPage id={1} navigate={vi.fn()} />)

    expect(await screen.findByRole('heading', { name: 'Twoje reguły' })).toBeInTheDocument()
    await userEvent.click(
      await screen.findByRole('button', { name: /Usuń regułę: Unikaj linii N1/ }),
    )

    await vi.waitFor(() => expect(calls(mock, '/routes/1/journeys')).toHaveLength(2))
  })

  it('shows the route, the time to leave and the variants', async () => {
    mockRoutes(base)

    render(<RouteDetailPage id={1} navigate={vi.fn()} />)

    expect(await screen.findByRole('heading', { name: 'Dom → Politechnika' })).toBeInTheDocument()
    expect(screen.getByText('Wrzeszcz PKP → Politechnika')).toBeInTheDocument()
    expect(await screen.findByRole('region', { name: 'Kiedy wyjść' })).toHaveTextContent(
      'Wyjdź o 07:42',
    )
    expect(screen.getByRole('link', { name: 'Edytuj' })).toHaveAttribute('href', '#/trasy/1/edytuj')
  })

  it('searches again for a later departure time', async () => {
    const mock = mockRoutes(base)
    render(<RouteDetailPage id={1} navigate={vi.fn()} />)
    await screen.findByRole('region', { name: 'Kiedy wyjść' })

    await userEvent.click(screen.getByRole('radio', { name: 'Za 15 min' }))

    await vi.waitFor(() => expect(calls(mock, '/journeys')).toHaveLength(2))
    const latest = new URL(String(calls(mock, '/journeys')[1][0]))
    expect(latest.searchParams.get('depart_at')).toMatch(/Z$/)
  })

  it('deletes the route after confirmation and goes back to the list', async () => {
    const navigate = vi.fn()
    const mock = mockRoutes({ ...base, 'DELETE /routes/1': { status: 204 } })
    render(<RouteDetailPage id={1} navigate={navigate} />)

    await userEvent.click(await screen.findByRole('button', { name: 'Usuń trasę' }))
    expect(screen.getByText(/Usunąć tę trasę\?/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Tak, usuń' }))

    await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith('/trasy'))
    expect(mock.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(true)
  })

  it('lets the user back out of deleting', async () => {
    mockRoutes(base)
    render(<RouteDetailPage id={1} navigate={vi.fn()} />)

    await userEvent.click(await screen.findByRole('button', { name: 'Usuń trasę' }))
    await userEvent.click(screen.getByRole('button', { name: 'Anuluj' }))

    expect(screen.getByRole('button', { name: 'Usuń trasę' })).toBeInTheDocument()
  })

  it('reports a failed deletion', async () => {
    const navigate = vi.fn()
    mockRoutes({ ...base, 'DELETE /routes/1': apiError(500, 'x', 'Nie udało się usunąć') })
    render(<RouteDetailPage id={1} navigate={navigate} />)

    await userEvent.click(await screen.findByRole('button', { name: 'Usuń trasę' }))
    await userEvent.click(screen.getByRole('button', { name: 'Tak, usuń' }))

    expect(await screen.findByText('Nie udało się usunąć')).toBeInTheDocument()
    expect(navigate).not.toHaveBeenCalled()
  })

  it('reports a missing route', async () => {
    mockRoutes({
      'GET /routes/1': apiError(404, 'route_not_found', 'Nie ma takiej trasy'),
      'GET /routes/1/journeys': apiError(404, 'route_not_found', 'Nie ma takiej trasy'),
    })

    render(<RouteDetailPage id={1} navigate={vi.fn()} />)

    expect(await screen.findByRole('alert')).toHaveTextContent('Nie ma takiej trasy')
  })
})

describe('RoutesPage load', () => {
  it('sends at most two journey searches to the server at once', async () => {
    const routes = [1, 2, 3, 4, 5].map((id) => ({ ...ROUTE, id, name: `Trasa ${id}` }))
    let inFlight = 0
    let peak = 0
    const handlers: Record<string, () => Promise<{ body: unknown }>> = {}
    for (const route of routes) {
      handlers[`GET /routes/${route.id}/journeys`] = async () => {
        inFlight += 1
        peak = Math.max(peak, inFlight)
        await new Promise((resolve) => setTimeout(resolve, 15))
        inFlight -= 1
        return { body: journeys() }
      }
    }
    mockRoutes({ 'GET /routes': { body: routes }, ...handlers })

    render(<RoutesPage />)

    await vi.waitFor(() => expect(screen.getAllByText(/Wyjdź o 07:42/)).toHaveLength(5))
    expect(peak).toBe(2)
  })
})

describe('RouteEditorPage', () => {
  const stops = { 'GET /places/search': { body: PLACES } }

  it('asks for every missing piece and does not call the API', async () => {
    const mock = mockRoutes({})
    render(<RouteEditorPage navigate={vi.fn()} />)

    await userEvent.click(screen.getByRole('button', { name: 'Zapisz trasę' }))

    expect(screen.getByText(/Podaj nazwę trasy/)).toBeInTheDocument()
    expect(screen.getByText(/przystanek startowy/)).toBeInTheDocument()
    expect(screen.getByText(/przystanek docelowy/)).toBeInTheDocument()
    expect(mock).not.toHaveBeenCalled()
  })

  it('creates a route and opens it', async () => {
    const navigate = vi.fn()
    const mock = mockRoutes({
      ...stops,
      'POST /routes': { status: 201, body: { ...ROUTE, id: 5 } },
    })
    render(<RouteEditorPage navigate={navigate} />)

    await userEvent.type(screen.getByLabelText('Nazwa trasy'), '  Dom → Uczelnia  ')
    await chooseStop('Skąd', 'wrz', 'Wrzeszcz PKP')
    await chooseStop('Dokąd', 'pol', 'Politechnika')
    await userEvent.click(screen.getByRole('button', { name: 'Zapisz trasę' }))

    await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith('/trasy/5'))
    const post = mock.mock.calls.find(([, init]) => init?.method === 'POST')
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({
      name: 'Dom → Uczelnia',
      origin: { label: 'Wrzeszcz PKP', lat: 54.381, lon: 18.604 },
      destination: { label: 'Politechnika', lat: 54.37, lon: 18.61 },
    })
  })

  it('allows adding and removing an optional intermediate via point in the route editor', async () => {
    const navigate = vi.fn()
    const mock = mockRoutes({
      ...stops,
      'POST /routes': { status: 201, body: { ...ROUTE, id: 6 } },
    })
    render(<RouteEditorPage navigate={navigate} />)

    await userEvent.type(screen.getByLabelText('Nazwa trasy'), 'Przez Galerię')
    await chooseStop('Skąd', 'wrz', 'Wrzeszcz PKP')
    await userEvent.click(screen.getByRole('button', { name: /Dodaj punkt pośredni/ }))
    await chooseStop('Przez', 'gale', 'Galeria Bałtycka')
    await chooseStop('Dokąd', 'pol', 'Politechnika')
    await userEvent.click(screen.getByRole('button', { name: 'Zapisz trasę' }))

    await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith('/trasy/6'))
    const post = mock.mock.calls.find(([, init]) => init?.method === 'POST')
    expect(JSON.parse(String(post?.[1]?.body))).toEqual({
      name: 'Przez Galerię',
      origin: { label: 'Wrzeszcz PKP', lat: 54.381, lon: 18.604 },
      via: { label: 'Galeria Bałtycka', lat: 54.3826, lon: 18.6007 },
      destination: { label: 'Politechnika', lat: 54.37, lon: 18.61 },
    })
  })

  it('loads an existing route with a via point and allows removing it', async () => {
    const routeWithVia = {
      ...ROUTE,
      via: { label: 'Galeria Bałtycka', lat: 54.3826, lon: 18.6007 },
    }
    const navigate = vi.fn()
    const mock = mockRoutes({
      'GET /routes/1': { body: routeWithVia },
      'PUT /routes/1': { body: ROUTE },
    })
    render(<RouteEditorPage id={1} navigate={navigate} />)

    expect(await screen.findByDisplayValue('Galeria Bałtycka')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Usuń punkt pośredni' }))
    expect(screen.queryByRole('combobox', { name: 'Przez' })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Zapisz trasę' }))

    await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith('/trasy/1'))
    const put = mock.mock.calls.find(([, init]) => init?.method === 'PUT')
    expect(JSON.parse(String(put?.[1]?.body)).via).toBeUndefined()
  })

  it('does not accept the same place as start and destination', async () => {
    mockRoutes(stops)
    render(<RouteEditorPage navigate={vi.fn()} />)

    await userEvent.type(screen.getByLabelText('Nazwa trasy'), 'Pętla')
    await chooseStop('Skąd', 'wrz', 'Wrzeszcz PKP')
    await chooseStop('Dokąd', 'wrz', 'Wrzeszcz PKP')
    await userEvent.click(screen.getByRole('button', { name: 'Zapisz trasę' }))

    expect(await screen.findByText(/różnymi miejscami/)).toBeInTheDocument()
  })

  it('shows the error returned by the server', async () => {
    mockRoutes({
      ...stops,
      'POST /routes': apiError(409, 'route_limit', 'Można zapisać najwyżej 50 tras'),
    })
    render(<RouteEditorPage navigate={vi.fn()} />)

    await userEvent.type(screen.getByLabelText('Nazwa trasy'), 'Trasa')
    await chooseStop('Skąd', 'wrz', 'Wrzeszcz PKP')
    await chooseStop('Dokąd', 'pol', 'Politechnika')
    await userEvent.click(screen.getByRole('button', { name: 'Zapisz trasę' }))

    expect(await screen.findByText('Można zapisać najwyżej 50 tras')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Zapisz trasę' })).toBeEnabled()
  })

  it('loads an existing route into the form and updates it', async () => {
    const navigate = vi.fn()
    const mock = mockRoutes({ 'GET /routes/1': { body: ROUTE }, 'PUT /routes/1': { body: ROUTE } })
    render(<RouteEditorPage id={1} navigate={navigate} />)

    const name = await screen.findByDisplayValue('Dom → Politechnika')
    expect(screen.getByRole('heading', { name: 'Edytuj trasę' })).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Skąd' })).toHaveValue('Wrzeszcz PKP')
    await userEvent.clear(name)
    await userEvent.type(name, 'Nowa nazwa')
    await userEvent.click(screen.getByRole('button', { name: 'Zapisz trasę' }))

    await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith('/trasy/1'))
    const put = mock.mock.calls.find(([, init]) => init?.method === 'PUT')
    expect(JSON.parse(String(put?.[1]?.body)).name).toBe('Nowa nazwa')
  })

  it('shows a loading state until the edited route arrives', async () => {
    mockRoutes({
      'GET /routes/1': async () => {
        await new Promise((resolve) => setTimeout(resolve, 30))
        return { body: ROUTE }
      },
    })

    render(<RouteEditorPage id={1} navigate={vi.fn()} />)

    expect(screen.getByRole('status', { name: 'Ładowanie' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Zapisz trasę' })).toBeNull()
    expect(await screen.findByDisplayValue('Dom → Politechnika')).toBeInTheDocument()
  })

  it('reports a route that cannot be loaded', async () => {
    mockRoutes({ 'GET /routes/1': apiError(404, 'route_not_found', 'Nie ma takiej trasy') })

    render(<RouteEditorPage id={1} navigate={vi.fn()} />)

    expect(await screen.findByRole('alert')).toHaveTextContent('Nie ma takiej trasy')
  })
})
