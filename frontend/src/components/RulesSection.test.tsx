import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Rule } from '../api/types'
import { apiError, mockRoutes } from '../test/api'
import { RulesSection } from './RulesSection'

afterEach(() => vi.unstubAllGlobals())

const RULE: Rule = {
  id: 9,
  route_id: 1,
  kind: 'penalty',
  line: '122',
  minutes: 10,
  from_time: '07:00',
  to_time: '09:00',
  days: [1, 2, 3, 4, 5],
  note: 'korek',
}

const bodies = (mock: ReturnType<typeof mockRoutes>, method: string) =>
  mock.mock.calls
    .filter(([, init]) => init?.method === method)
    .map(([url, init]) => ({
      path: new URL(String(url)).pathname,
      body: init?.body ? JSON.parse(String(init.body)) : null,
    }))

describe('RulesSection', () => {
  it('lists the rules of the route in plain words', async () => {
    mockRoutes({ 'GET /routes/1/rules': { body: [RULE] } })

    render(<RulesSection routeId={1} onChange={vi.fn()} />)

    expect(await screen.findByText('Linia 122: +10 min · 07:00–09:00 · pn–pt')).toBeInTheDocument()
    expect(screen.getByText(/korek/)).toBeInTheDocument()
  })

  it('gives text fields an explicit type, so they get the same styling as other inputs', async () => {
    mockRoutes({ 'GET /routes/1/rules': { body: [] } })
    render(<RulesSection routeId={1} onChange={vi.fn()} />)
    await userEvent.click(await screen.findByRole('button', { name: 'Nowa reguła' }))

    expect(screen.getByRole('textbox', { name: 'Linia' })).toHaveAttribute('type', 'text')
    expect(screen.getByRole('textbox', { name: /Notatka/ })).toHaveAttribute('type', 'text')
  })

  it('says when there are no rules yet', async () => {
    mockRoutes({ 'GET /routes/1/rules': { body: [] } })

    render(<RulesSection routeId={1} onChange={vi.fn()} />)

    expect(await screen.findByText('Ta trasa nie ma jeszcze reguł.')).toBeInTheDocument()
  })

  it('adds a penalty with hours and days, then reloads rules and journeys', async () => {
    let saved = false
    const mock = mockRoutes({
      'GET /routes/1/rules': () => ({ body: saved ? [RULE] : [] }),
      'POST /routes/1/rules': () => {
        saved = true
        return { status: 201, body: RULE }
      },
    })
    const onChange = vi.fn()
    render(<RulesSection routeId={1} onChange={onChange} />)
    await screen.findByText('Ta trasa nie ma jeszcze reguł.')

    await userEvent.click(screen.getByRole('button', { name: 'Nowa reguła' }))
    await userEvent.type(screen.getByRole('textbox', { name: 'Linia' }), '122')
    await userEvent.clear(screen.getByRole('spinbutton', { name: 'Ile minut doliczyć' }))
    await userEvent.type(screen.getByRole('spinbutton', { name: 'Ile minut doliczyć' }), '15')
    await userEvent.type(screen.getByLabelText('Od'), '07:00')
    await userEvent.type(screen.getByLabelText('Do'), '09:00')
    await userEvent.click(screen.getByRole('checkbox', { name: 'pn' }))
    await userEvent.click(screen.getByRole('checkbox', { name: 'wt' }))
    await userEvent.click(screen.getByRole('checkbox', { name: 'wt' })) // odznaczenie
    await userEvent.click(screen.getByRole('button', { name: 'Dodaj regułę' }))

    await waitFor(() => expect(onChange).toHaveBeenCalledTimes(1))
    expect(bodies(mock, 'POST')[0].body).toEqual({
      kind: 'penalty',
      line: '122',
      minutes: 15,
      from_time: '07:00',
      to_time: '09:00',
      days: [1],
      note: '',
    })
    expect(await screen.findByText(/Linia 122: \+10 min/)).toBeInTheDocument()
    expect(screen.queryByRole('form', { name: 'Reguła' })).toBeNull()
  })

  it('shows field errors before sending and focuses the line field', async () => {
    const mock = mockRoutes({ 'GET /routes/1/rules': { body: [] } })
    render(<RulesSection routeId={1} onChange={vi.fn()} />)
    await screen.findByText('Ta trasa nie ma jeszcze reguł.')

    await userEvent.click(screen.getByRole('button', { name: 'Nowa reguła' }))
    await userEvent.clear(screen.getByRole('spinbutton', { name: 'Ile minut doliczyć' }))
    await userEvent.type(screen.getByLabelText('Od'), '07:00')
    await userEvent.click(screen.getByRole('button', { name: 'Dodaj regułę' }))

    const line = screen.getByRole('textbox', { name: 'Linia' })
    expect(line).toBeInvalid()
    expect(line).toHaveFocus()
    expect(line).toHaveAccessibleDescription(/numer linii/)
    expect(
      screen.getByRole('spinbutton', { name: 'Ile minut doliczyć' }),
    ).toHaveAccessibleDescription(/od 1 do 60/)
    expect(screen.getByText('Podaj obie godziny albo żadnej.')).toBeInTheDocument()
    expect(bodies(mock, 'POST')).toHaveLength(0)
  })

  it('edits an existing rule (switching it to "avoid") and can cancel', async () => {
    const mock = mockRoutes({
      'GET /routes/1/rules': { body: [RULE] },
      'PUT /routes/1/rules/9': { body: { ...RULE, kind: 'avoid', minutes: 0 } },
    })
    render(<RulesSection routeId={1} onChange={vi.fn()} />)

    await userEvent.click(await screen.findByRole('button', { name: /Zmień regułę/ }))
    expect(screen.getByRole('textbox', { name: 'Linia' })).toHaveValue('122')
    expect(screen.getByRole('checkbox', { name: 'pt' })).toBeChecked()
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Rodzaj' }), 'avoid')
    expect(screen.queryByRole('spinbutton')).toBeNull() // „unikaj” nie ma minut
    await userEvent.click(screen.getByRole('button', { name: 'Zapisz regułę' }))

    await waitFor(() => expect(bodies(mock, 'PUT')).toHaveLength(1))
    expect(bodies(mock, 'PUT')[0].body).toMatchObject({
      kind: 'avoid',
      minutes: 0,
      days: [1, 2, 3, 4, 5],
    })

    await userEvent.click(await screen.findByRole('button', { name: /Zmień regułę/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Anuluj' }))
    expect(screen.getByRole('button', { name: 'Nowa reguła' })).toBeInTheDocument()
  })

  it('deletes a rule and reports server errors', async () => {
    let deleted = false
    const onChange = vi.fn()
    mockRoutes({
      'GET /routes/1/rules': () => ({ body: deleted ? [] : [RULE] }),
      'DELETE /routes/1/rules/9': () => {
        deleted = true
        return { status: 204 }
      },
    })
    const { unmount } = render(<RulesSection routeId={1} onChange={onChange} />)

    await userEvent.click(await screen.findByRole('button', { name: /Usuń regułę/ }))

    expect(await screen.findByText('Ta trasa nie ma jeszcze reguł.')).toBeInTheDocument()
    expect(onChange).toHaveBeenCalledTimes(1)
    unmount()

    mockRoutes({
      'GET /routes/1/rules': { body: [RULE] },
      'DELETE /routes/1/rules/9': apiError(404, 'rule_not_found', 'Nie ma takiej reguły'),
      'POST /routes/1/rules': apiError(409, 'rule_limit', 'Limit 20 reguł'),
    })
    render(<RulesSection routeId={1} onChange={vi.fn()} />)
    await userEvent.click(await screen.findByRole('button', { name: /Usuń regułę/ }))
    expect(await screen.findByText('Nie ma takiej reguły')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Nowa reguła' }))
    await userEvent.type(screen.getByRole('textbox', { name: 'Linia' }), '6')
    await userEvent.type(screen.getByRole('textbox', { name: /Notatka/ }), 'test')
    await userEvent.click(screen.getByRole('button', { name: 'Dodaj regułę' }))
    const form = screen.getByRole('form', { name: 'Reguła' })
    expect(await within(form).findByText('Limit 20 reguł')).toBeInTheDocument()
  })

  it('shows a loading error with retry', async () => {
    let attempts = 0
    mockRoutes({
      'GET /routes/1/rules': () =>
        ++attempts === 1 ? apiError(500, 'x', 'Serwer nie działa') : { body: [] },
    })
    render(<RulesSection routeId={1} onChange={vi.fn()} />)

    await userEvent.click(await screen.findByRole('button', { name: 'Spróbuj ponownie' }))

    expect(await screen.findByText('Ta trasa nie ma jeszcze reguł.')).toBeInTheDocument()
  })
})
