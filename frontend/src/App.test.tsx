import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { DEMO_VIDEO_URL } from './components/BrandBar'
import { journeys, mockRoutes, ROUTE } from './test/api'

beforeEach(() => {
  window.localStorage.clear()
  window.history.replaceState(null, '', '/')
  delete document.documentElement.dataset.design
})

afterEach(() => {
  vi.unstubAllGlobals()
  window.localStorage.clear()
  window.location.hash = ''
  delete document.documentElement.dataset.design
})

const api = {
  'GET /routes': { body: [ROUTE] },
  'GET /routes/1': { body: ROUTE },
  'GET /routes/1/rules': { body: [] },
  'GET /stops/nearby': { body: [] },
  'GET /routes/1/journeys': { body: journeys() },
  'GET /vehicles': { body: [] },
}

describe('App routing', () => {
  it('names the browser tab after the current page', async () => {
    mockRoutes(api)
    window.location.hash = '#/trasy'

    render(<App />)

    await screen.findByRole('heading', { name: 'Moje trasy' })
    expect(document.title).toBe('Moje trasy · GoGdańsk')
  })

  it('opens the map with the planner in Szałwia style by default and mounts the top style switcher', async () => {
    mockRoutes(api)

    render(<App />)

    expect(document.title).toBe('GoGdańsk')
    expect(document.documentElement.dataset.design).toBe('szalwia')
    expect(screen.getByRole('region', { name: 'Planer trasy' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Mapa', current: 'page' })).toBeInTheDocument()
    const brandLink = screen.getByRole('link', { name: 'GoGdańsk' })
    expect(brandLink).toHaveAttribute('href', '#/')
    const brandMark = brandLink.querySelector('img.brand__mark')
    expect(brandMark).toHaveAttribute('alt', '')
    expect(brandMark).toHaveAttribute('width', '48')
    expect(brandMark).toHaveAttribute('height', '48')
    const switcher = screen.getByRole('toolbar', { name: 'Styl interfejsu' })
    expect(switcher).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Szałwia', pressed: true })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Karbon' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Krem', pressed: false })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Grafit', pressed: false })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Otwórz asystenta głosowego' })).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: 'GoGdańsk' })).toHaveLength(1)
    expect(screen.getAllByRole('link', { name: 'Mapa' })).toHaveLength(1)
    expect(screen.getAllByRole('link', { name: 'Moje trasy' })).toHaveLength(1)
    const filmButton = screen.getByRole('button', { name: 'Film z prezentacją aplikacji' })
    expect(document.querySelector('video')).toBeNull()
    await userEvent.click(filmButton)
    expect(document.querySelector('video')).toHaveAttribute('src', DEMO_VIDEO_URL)
    await userEvent.click(screen.getByRole('button', { name: 'Zamknij film', hidden: true }))
    await waitFor(() => expect(document.querySelector('video')).toBeNull())
  })

  it('opens "Moje trasy" inside the persistent map interface without unmounting the workspace', async () => {
    mockRoutes(api)
    window.location.hash = '#/trasy'

    const { container } = render(<App />)

    expect(await screen.findByRole('heading', { name: 'Moje trasy' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Moje trasy', current: 'page' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Planer trasy' })).toBeInTheDocument()
    expect(container.querySelector('.app--map')).toBeInTheDocument()
  })

  it.each([
    ['#/trasy/nowa', 'Nowa trasa'],
    ['#/trasy/1', 'Dom → Politechnika'],
    ['#/trasy/1/edytuj', 'Edytuj trasę'],
  ])('shows the right page for %s', async (hash, heading) => {
    mockRoutes(api)
    window.location.hash = hash

    render(<App />)

    expect(await screen.findByRole('heading', { name: heading })).toBeInTheDocument()
  })

  it.each(['#/trasy/abc', '#/trasy/abc/edytuj', '#/nie-ma-takiej'])(
    'shows a friendly "not found" page for %s without calling the API',
    async (hash) => {
      const mock = mockRoutes({})
      window.location.hash = hash

      render(<App />)

      expect(
        await screen.findByRole('heading', { name: 'Nie znaleziono takiej strony' }),
      ).toBeInTheDocument()
      expect(screen.getAllByRole('link', { name: 'Moje trasy' })).toHaveLength(2) // menu i przycisk na stronie
      expect(mock).not.toHaveBeenCalled()
    },
  )

  it('credits the data source on every page', async () => {
    mockRoutes(api)

    const { unmount } = render(<App />)
    expect(screen.getByText(/ZTM Gdańsk \(otwarte dane\)/)).toBeInTheDocument()
    unmount()

    window.location.hash = '#/trasy'
    render(<App />)
    expect(screen.getByText(/ZTM Gdańsk \(otwarte dane\)/)).toBeInTheDocument()
    await screen.findByRole('heading', { name: 'Moje trasy' })
  })

  it('switches active style live on map workspace and also shows switcher in header on unknown routes', async () => {
    mockRoutes(api)
    const view = render(<App />)

    fireEvent.click(screen.getByRole('button', { name: 'Krem' }))
    expect(document.documentElement.dataset.design).toBe('krem')
    expect(screen.getByRole('button', { name: 'Krem', pressed: true })).toBeInTheDocument()

    view.unmount()
    window.location.hash = '#/nie-ma-takiej'
    render(<App />)

    expect(
      await screen.findByRole('heading', { name: 'Nie znaleziono takiej strony' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('toolbar', { name: 'Styl interfejsu' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Krem', pressed: true })).toBeInTheDocument()
  })
})
