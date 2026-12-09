import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { AssistantProposal, AssistantReply } from '../api/types'
import { apiError, mockRoutes } from '../test/api'
import { VoiceAssistant } from './VoiceAssistant'

const wav = vi.hoisted(() => ({ convert: vi.fn(async () => 'QUJD') }))
vi.mock('../lib/wav', () => ({ recordingToWavBase64: wav.convert }))

afterEach(() => {
  vi.unstubAllGlobals()
  wav.convert.mockReset()
  wav.convert.mockImplementation(async () => 'QUJD')
})

const hit = (label: string, lat = 54.38, lon = 18.6) => ({
  label,
  subtitle: '',
  lat,
  lon,
  kind: 'place' as const,
})

const proposal = (overrides: Partial<AssistantProposal> = {}): AssistantProposal => ({
  label: 'Plaża Brzeźno',
  reason: 'Najbliższa plaża, jeden tramwaj.',
  origin: hit('Galeria Bałtycka'),
  via: null,
  destination: hit('Plaża Brzeźno', 54.41, 18.62),
  depart_in_minutes: 0,
  summary: {
    leave_at: '2026-11-13T10:02:00+01:00',
    arrive_at: '2026-11-13T10:24:00+01:00',
    duration_minutes: 22,
    transfers: 0,
    walk_minutes: 6,
    lines: ['8'],
    source: 'scheduled',
  },
  ...overrides,
})

const reply = (overrides: Partial<AssistantReply> = {}): AssistantReply => ({
  kind: 'proposals',
  heard: 'spod galerii nad morze',
  message: 'Mam dwie plaże do wyboru.',
  question: null,
  options: [],
  proposals: [proposal()],
  ...overrides,
})

const ENABLED = { body: { enabled: true, provider: 'gemini', demo_url: null } }

function bodies(mock: ReturnType<typeof mockRoutes>) {
  return mock.mock.calls
    .filter(([, init]) => init?.method === 'POST')
    .map(([, init]) => JSON.parse(String(init?.body)))
}

class FakeRecorder {
  static instances: FakeRecorder[] = []
  state = 'inactive'
  mimeType = 'audio/webm'
  ondataavailable: ((event: { data: Blob }) => void) | null = null
  onstop: (() => void) | null = null
  readonly stream: MediaStream
  constructor(stream: MediaStream) {
    this.stream = stream
    FakeRecorder.instances.push(this)
  }
  start() {
    this.state = 'recording'
  }
  stop() {
    this.state = 'inactive'
    this.ondataavailable?.({ data: new Blob(['abc']) })
    this.onstop?.()
  }
}

function stubMicrophone(
  getUserMedia = vi.fn(async () => ({ getTracks: () => [{ stop: vi.fn() }] })),
) {
  FakeRecorder.instances = []
  vi.stubGlobal('MediaRecorder', FakeRecorder)
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: { getUserMedia },
  })
  return getUserMedia
}

async function openOverlay() {
  await userEvent.click(screen.getByRole('button', { name: 'Otwórz asystenta głosowego' }))
  return screen.getByRole('region', { name: 'Powiedz, skąd i dokąd chcesz jechać' })
}

describe('VoiceAssistant', () => {
  it('renders only a trigger icon until clicked, opens inline overlay, focuses mic, and closes on pick', async () => {
    const mock = mockRoutes({ 'GET /assistant': ENABLED, 'POST /assistant': { body: reply() } })
    const onPick = vi.fn()
    const onOpenChange = vi.fn()
    render(<VoiceAssistant here={[54.38, 18.6]} onPick={onPick} onOpenChange={onOpenChange} />)

    expect(
      screen.queryByRole('region', { name: 'Powiedz, skąd i dokąd chcesz jechać' }),
    ).not.toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

    const overlay = await openOverlay()
    expect(overlay.tagName).toBe('SECTION')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Mów do asystenta' })).toHaveFocus()
    expect(onOpenChange).toHaveBeenCalledWith(true)

    await userEvent.type(screen.getByLabelText('Napisz do asystenta'), 'spod galerii nad morze')
    await userEvent.click(screen.getByRole('button', { name: 'Zapytaj' }))

    expect(await screen.findByText('Mam dwie plaże do wyboru.')).toBeInTheDocument()
    expect(screen.getByText(/spod galerii nad morze/)).toBeInTheDocument()
    expect(
      screen.getByText('Wyjście 10:02 · 22 min · linie 8 · bez przesiadek'),
    ).toBeInTheDocument()
    expect(bodies(mock)[0]).toEqual({
      text: 'spod galerii nad morze',
      here: { lat: 54.38, lon: 18.6 },
    })

    await userEvent.click(screen.getByRole('button', { name: /Plaża Brzeźno/ }))
    expect(onPick).toHaveBeenCalledWith(proposal())
    expect(onOpenChange).toHaveBeenLastCalledWith(false)
    expect(
      screen.queryByRole('region', { name: 'Powiedz, skąd i dokąd chcesz jechać' }),
    ).not.toBeInTheDocument()
  })

  it('answers a follow-up question with the previous exchange and shows trips without a connection', async () => {
    let call = 0
    const mock = mockRoutes({
      'GET /assistant': ENABLED,
      'POST /assistant': () => {
        call += 1
        return call === 1
          ? {
              body: reply({
                kind: 'question',
                heard: 'z galerii',
                message: 'Którą galerię masz na myśli?',
                question: 'Którą galerię masz na myśli?',
                options: ['Galeria Bałtycka', 'Madison'],
                proposals: [],
              }),
            }
          : {
              body: reply({
                proposals: [
                  proposal({
                    summary: null,
                    reason: '',
                    via: hit('Wrzeszcz PKP'),
                  }),
                  proposal({
                    label: 'Plaża Stogi',
                    destination: hit('Plaża Stogi', 54.37, 18.72),
                    summary: { ...proposal().summary!, transfers: 1, lines: [] },
                  }),
                ],
              }),
            }
      },
    })
    render(<VoiceAssistant here={null} onPick={vi.fn()} />)
    await openOverlay()

    await userEvent.type(screen.getByLabelText('Napisz do asystenta'), 'z galerii')
    await userEvent.click(screen.getByRole('button', { name: 'Zapytaj' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Madison' }))

    expect(await screen.findByText('Brak połączenia w najbliższych 45 min')).toBeInTheDocument()
    expect(screen.getByText('Galeria Bałtycka → Wrzeszcz PKP → Plaża Brzeźno')).toBeInTheDocument()
    expect(screen.getByText('Wyjście 10:02 · 22 min · przesiadki: 1')).toBeInTheDocument()
    expect(bodies(mock)[1]).toEqual({
      text: 'Madison',
      previous: { heard: 'z galerii', question: 'Którą galerię masz na myśli?' },
    })
  })

  it('shows waving mic halo when recording and GoGdańsk logo searching state with cancel', async () => {
    let resolveAsk!: (value: Response) => void
    mockRoutes({
      'GET /assistant': ENABLED,
      'POST /assistant': () =>
        new Promise<Response>((resolve) => {
          resolveAsk = resolve
        }) as unknown as { body: AssistantReply },
    })
    stubMicrophone()
    render(<VoiceAssistant here={null} onPick={vi.fn()} />)

    const overlay = await openOverlay()
    const mic = screen.getByRole('button', { name: 'Mów do asystenta' })

    await userEvent.click(mic)
    expect(overlay).toHaveClass('voice-overlay--recording')
    expect(mic).toHaveClass('voice__mic--recording')
    expect(mic.closest('.voice__mic-wrap')).toHaveClass('voice__mic-wrap--recording')
    expect(overlay.querySelectorAll('.voice__wave-ring')).toHaveLength(2)
    expect(overlay.querySelector('.voice__halo')).toBeInTheDocument()
    expect(mic).toHaveAttribute('aria-pressed', 'true')
    expect(overlay.querySelectorAll('.voice__wave-wing--left .voice__wing-bar')).toHaveLength(10)
    expect(overlay.querySelectorAll('.voice__wave-wing--right .voice__wing-bar')).toHaveLength(10)
    expect(mic.querySelector('svg')).toBeInTheDocument()
    expect(screen.getByText('0:00')).toBeInTheDocument()
    expect(screen.getByText('Nagrywam... Kliknij, aby zakończyć')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Zatrzymaj i wyślij' }))

    expect(
      await screen.findByText('GoGdańsk szuka dla Ciebie najlepszej trasy'),
    ).toBeInTheDocument()
    expect(screen.getByText('Proszę czekać…')).toBeInTheDocument()
    expect(overlay).toHaveClass('voice-overlay--searching')
    expect(overlay.querySelector('img.voice-searching__logo')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Anuluj szukanie' }))
    expect(screen.getByRole('button', { name: 'Mów do asystenta' })).toBeInTheDocument()
    expect(overlay).not.toHaveClass('voice-overlay--searching')
    resolveAsk?.(new Response(JSON.stringify(reply()), { status: 200 }))
  })

  it('explains how to enable the assistant when the server has no key', async () => {
    const mock = mockRoutes({
      'GET /assistant': {
        body: { enabled: false, provider: 'gemini', demo_url: 'https://demo.test' },
      },
    })
    render(<VoiceAssistant here={null} onPick={vi.fn()} />)
    await waitFor(() => expect(mock).toHaveBeenCalledTimes(1))
    await openOverlay()

    await userEvent.click(screen.getByRole('button', { name: 'Mów do asystenta' }))
    expect(screen.getByRole('status')).toHaveTextContent('GEMINI_API_KEY')
    expect(
      screen.getByRole('link', { name: 'Wypróbuj asystenta w wersji online' }),
    ).toHaveAttribute('href', 'https://demo.test')

    await userEvent.type(screen.getByLabelText('Napisz do asystenta'), 'na dworzec')
    await userEvent.click(screen.getByRole('button', { name: 'Zapytaj' }))
    expect(bodies(mock)).toEqual([])
  })

  it('switches to the disabled notice when the server reports a missing key and shows other errors', async () => {
    let call = 0
    mockRoutes({
      'GET /assistant': apiError(500, 'internal_error', 'x'),
      'POST /assistant': () => {
        call += 1
        return call === 1
          ? apiError(503, 'assistant_disabled', 'Brak klucza GEMINI_API_KEY w backend/.env')
          : apiError(503, 'assistant_unavailable', 'Asystent chwilowo nie odpowiada')
      },
    })
    render(<VoiceAssistant here={null} onPick={vi.fn()} />)
    await openOverlay()

    await userEvent.type(screen.getByLabelText('Napisz do asystenta'), 'na dworzec')
    await userEvent.click(screen.getByRole('button', { name: 'Zapytaj' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Brak klucza GEMINI_API_KEY')
    // bez demo_url z serwera nie obiecujemy działającej wersji gdzie indziej
    expect(
      screen.queryByRole('link', { name: 'Wypróbuj asystenta w wersji online' }),
    ).not.toBeInTheDocument()
  })

  it('shows a server error as an alert', async () => {
    mockRoutes({
      'GET /assistant': ENABLED,
      'POST /assistant': apiError(503, 'assistant_unavailable', 'Asystent chwilowo nie odpowiada'),
    })
    render(<VoiceAssistant here={null} onPick={vi.fn()} />)
    await openOverlay()

    await userEvent.type(screen.getByLabelText('Napisz do asystenta'), 'na dworzec')
    await userEvent.click(screen.getByRole('button', { name: 'Zapytaj' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Asystent chwilowo nie odpowiada')
  })

  it('records speech, converts it to WAV and sends it to the assistant', async () => {
    const mock = mockRoutes({ 'GET /assistant': ENABLED, 'POST /assistant': { body: reply() } })
    const getUserMedia = stubMicrophone()
    render(<VoiceAssistant here={null} onPick={vi.fn()} />)
    await openOverlay()
    const mic = screen.getByRole('button', { name: 'Mów do asystenta' })

    await userEvent.click(mic)
    expect(getUserMedia).toHaveBeenCalledWith({ audio: true })
    expect(mic).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByText('Nagrywam... Kliknij, aby zakończyć')).toBeInTheDocument()

    await userEvent.click(mic)

    expect(await screen.findByText('Mam dwie plaże do wyboru.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Mów do asystenta' })).toHaveAttribute(
      'aria-pressed',
      'false',
    )
    expect(wav.convert).toHaveBeenCalledTimes(1)
    expect(bodies(mock)[0]).toEqual({ audio_base64: 'QUJD', mime_type: 'audio/wav' })
  })

  it('reports a blocked microphone, an unreadable recording and a browser without recording', async () => {
    mockRoutes({ 'GET /assistant': ENABLED })
    stubMicrophone(
      vi.fn(async () => {
        throw new DOMException('denied', 'NotAllowedError')
      }),
    )
    const { unmount } = render(<VoiceAssistant here={null} onPick={vi.fn()} />)
    await openOverlay()
    await userEvent.click(screen.getByRole('button', { name: 'Mów do asystenta' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Brak dostępu do mikrofonu')
    unmount()

    stubMicrophone()
    wav.convert.mockRejectedValueOnce(new Error('decode'))
    const second = render(<VoiceAssistant here={null} onPick={vi.fn()} />)
    await openOverlay()
    const mic = screen.getByRole('button', { name: 'Mów do asystenta' })
    await userEvent.click(mic)
    await userEvent.click(mic)
    expect(await screen.findByRole('alert')).toHaveTextContent('Nie udało się odczytać nagrania')
    second.unmount()

    vi.stubGlobal('MediaRecorder', undefined)
    render(<VoiceAssistant here={null} onPick={vi.fn()} />)
    await openOverlay()
    await userEvent.click(screen.getByRole('button', { name: 'Mów do asystenta' }))
    expect(screen.getByRole('status')).toHaveTextContent('Ta przeglądarka nie nagrywa dźwięku')
  })

  it('cancels ongoing recording on close button, Escape, and header toggle, and stops on unmount', async () => {
    const mock = mockRoutes({ 'GET /assistant': ENABLED })
    const stopTrack = vi.fn()
    stubMicrophone(vi.fn(async () => ({ getTracks: () => [{ stop: stopTrack }] })))
    const { unmount } = render(<VoiceAssistant here={null} onPick={vi.fn()} />)

    await openOverlay()
    await userEvent.click(screen.getByRole('button', { name: 'Mów do asystenta' }))
    expect(FakeRecorder.instances[0].state).toBe('recording')

    // Zamknięcie klawiszem Escape przerywa nagrywanie i przywraca fokus do ikony w nagłówku.
    await userEvent.keyboard('{Escape}')
    expect(
      screen.queryByRole('region', { name: 'Powiedz, skąd i dokąd chcesz jechać' }),
    ).not.toBeInTheDocument()
    expect(FakeRecorder.instances[0].state).toBe('inactive')
    expect(stopTrack).toHaveBeenCalled()
    expect(bodies(mock)).toEqual([])
    expect(screen.getByRole('button', { name: 'Otwórz asystenta głosowego' })).toHaveFocus()

    // Zamknięcie ponownym kliknięciem ikony w nagłówku.
    await openOverlay()
    await userEvent.click(screen.getByRole('button', { name: 'Mów do asystenta' }))
    await userEvent.click(screen.getByRole('button', { name: 'Zamknij asystenta głosowego' }))
    expect(
      screen.queryByRole('region', { name: 'Powiedz, skąd i dokąd chcesz jechać' }),
    ).not.toBeInTheDocument()

    // Ponowne otwarcie i zamknięcie przyciskiem „Zamknij okno asystenta” oraz unmount.
    await openOverlay()
    await userEvent.click(screen.getByRole('button', { name: 'Mów do asystenta' }))
    await userEvent.click(screen.getByRole('button', { name: 'Zamknij okno asystenta' }))
    expect(
      screen.queryByRole('region', { name: 'Powiedz, skąd i dokąd chcesz jechać' }),
    ).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Otwórz asystenta głosowego' })).toHaveFocus()

    await openOverlay()
    await userEvent.click(screen.getByRole('button', { name: 'Mów do asystenta' }))
    unmount()
    expect(FakeRecorder.instances.at(-1)?.state).toBe('inactive')
  })

  it('asks for the microphone only once while permission is pending and frees a late stream after closing', async () => {
    let grant: (stream: unknown) => void = () => undefined
    const stopTrack = vi.fn()
    const getUserMedia = vi.fn(
      () =>
        new Promise((resolve) => {
          grant = resolve
        }),
    )
    stubMicrophone(getUserMedia as never)
    mockRoutes({ 'GET /assistant': ENABLED })
    render(<VoiceAssistant here={null} onPick={vi.fn()} />)
    await openOverlay()
    const mic = screen.getByRole('button', { name: 'Mów do asystenta' })

    await userEvent.click(mic)
    await userEvent.click(mic) // drugie kliknięcie, gdy przeglądarka jeszcze pyta o zgodę
    expect(getUserMedia).toHaveBeenCalledTimes(1)

    await userEvent.click(screen.getByRole('button', { name: 'Zamknij okno asystenta' }))
    grant({ getTracks: () => [{ stop: stopTrack }] })

    await waitFor(() => expect(stopTrack).toHaveBeenCalled()) // mikrofon zwolniony, nic nie nagrywa
    expect(FakeRecorder.instances).toHaveLength(0)
  })

  it('does not report a blocked microphone for a request from a closed panel', async () => {
    let refuse: (reason: unknown) => void = () => undefined
    stubMicrophone(
      vi.fn(
        () =>
          new Promise((_, reject) => {
            refuse = reject
          }),
      ) as never,
    )
    mockRoutes({ 'GET /assistant': ENABLED })
    render(<VoiceAssistant here={null} onPick={vi.fn()} />)
    await openOverlay()
    await userEvent.click(screen.getByRole('button', { name: 'Mów do asystenta' }))
    await userEvent.click(screen.getByRole('button', { name: 'Zamknij okno asystenta' }))
    refuse(new DOMException('denied', 'NotAllowedError'))

    await openOverlay()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('tells the user when nothing was recorded', async () => {
    mockRoutes({ 'GET /assistant': ENABLED })
    stubMicrophone()
    class SilentRecorder extends FakeRecorder {
      stop() {
        this.state = 'inactive'
        this.onstop?.() // zero kawałków dźwięku
      }
    }
    vi.stubGlobal('MediaRecorder', SilentRecorder)
    render(<VoiceAssistant here={null} onPick={vi.fn()} />)
    await openOverlay()
    const mic = screen.getByRole('button', { name: 'Mów do asystenta' })

    await userEvent.click(mic)
    await userEvent.click(await screen.findByRole('button', { name: 'Zatrzymaj i wyślij' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Nie nagrano dźwięku')
  })

  it('lists proposals with the same places separately and names every configuration mode when disabled', async () => {
    mockRoutes({
      'GET /assistant': { body: { enabled: false, provider: 'gemini', demo_url: null } },
    })
    const { unmount } = render(<VoiceAssistant here={null} onPick={vi.fn()} />)
    await openOverlay()
    await userEvent.click(screen.getByRole('button', { name: 'Mów do asystenta' }))
    expect(screen.getByRole('status')).toHaveTextContent('service_account')
    expect(screen.getByRole('status')).toHaveTextContent('jest w tej wersji wyłączony')
    expect(screen.getByRole('status')).not.toHaveTextContent('jpajak479')
    expect(
      screen.queryByRole('link', { name: 'Wypróbuj asystenta w wersji online' }),
    ).not.toBeInTheDocument()
    unmount()

    mockRoutes({
      'GET /assistant': ENABLED,
      'POST /assistant': {
        body: reply({
          proposals: [
            proposal({ label: 'Teraz' }),
            proposal({ label: 'Za 25 min', depart_in_minutes: 25 }),
          ],
        }),
      },
    })
    render(<VoiceAssistant here={null} onPick={vi.fn()} />)
    await openOverlay()
    await userEvent.type(screen.getByLabelText('Napisz do asystenta'), 'na plażę')
    await userEvent.click(screen.getByRole('button', { name: 'Zapytaj' }))

    expect(await screen.findByRole('button', { name: /Teraz/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Za 25 min/ })).toBeInTheDocument()
  })

  it('keeps submit disabled while empty, enables on first char, shows privacy lock and submits suggestion chips', async () => {
    const mock = mockRoutes({ 'GET /assistant': ENABLED, 'POST /assistant': { body: reply() } })
    stubMicrophone()
    render(<VoiceAssistant here={[54.38, 18.6]} onPick={vi.fn()} />)
    const overlay = await openOverlay()

    const input = screen.getByPlaceholderText('Np. z Wrzeszcza na Jelitkowo...')
    const submit = screen.getByRole('button', { name: 'Zapytaj' })
    expect(submit).toBeDisabled()
    expect(overlay.querySelector('.voice__hint svg.voice__hint-icon')).toHaveAttribute(
      'aria-hidden',
      'true',
    )

    await userEvent.type(input, '   ')
    expect(submit).toBeDisabled()
    await userEvent.type(input, 'a')
    expect(submit).toBeEnabled()
    await userEvent.clear(input)
    expect(submit).toBeDisabled()

    expect(screen.getByRole('button', { name: 'Z Gdańska Głównego na Brzeźno' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Kiedy tramwaj z Oliwy do centrum?' })).toBeVisible()
    expect(
      screen.getByRole('button', { name: 'Spod Galerii Bałtyckiej na Zaspa SKM' }),
    ).toBeVisible()

    // Podpowiedzi chowają się na czas nagrywania i wracają po zatrzymaniu/odpowiedzi.
    await userEvent.click(screen.getByRole('button', { name: 'Mów do asystenta' }))
    expect(
      screen.queryByRole('button', { name: 'Z Gdańska Głównego na Brzeźno' }),
    ).not.toBeInTheDocument()

    // Zamknięcie i ponowne otwarcie przywraca listę podpowiedzi, a kliknięcie wysyła zapytanie.
    await userEvent.keyboard('{Escape}')
    await openOverlay()
    await userEvent.click(screen.getByRole('button', { name: 'Z Gdańska Głównego na Brzeźno' }))

    expect(await screen.findByText('Mam dwie plaże do wyboru.')).toBeInTheDocument()
    expect(bodies(mock)[0]).toEqual({
      text: 'Z Gdańska Głównego na Brzeźno',
      here: { lat: 54.38, lon: 18.6 },
    })
    expect(
      screen.queryByRole('button', { name: 'Z Gdańska Głównego na Brzeźno' }),
    ).not.toBeInTheDocument()
  })

  it('shows configuration notice when clicking a suggestion chip while assistant is disabled', async () => {
    const mock = mockRoutes({
      'GET /assistant': { body: { enabled: false, provider: 'gemini', demo_url: null } },
    })
    render(<VoiceAssistant here={null} onPick={vi.fn()} />)
    await waitFor(() => expect(mock).toHaveBeenCalledTimes(1))
    await openOverlay()

    await userEvent.click(screen.getByRole('button', { name: 'Kiedy tramwaj z Oliwy do centrum?' }))
    expect(await screen.findByRole('status')).toHaveTextContent('GEMINI_API_KEY')
    expect(bodies(mock)).toEqual([])
  })

  it('renders inline section overlay with outer scrollport and closes on Escape even when dialog.showModal exists', async () => {
    mockRoutes({ 'GET /assistant': ENABLED })
    const proto = HTMLDialogElement.prototype as unknown as { showModal?: () => void }
    const origShowModal = proto.showModal
    proto.showModal = vi.fn()
    try {
      render(<VoiceAssistant here={null} onPick={vi.fn()} />)
      const overlay = await openOverlay()
      expect(overlay).toHaveClass('voice-overlay', 'scroller')
      expect(overlay.querySelector('.voice-overlay__body')).not.toHaveClass('scroller')
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

      await userEvent.keyboard('{Escape}')
      expect(
        screen.queryByRole('region', { name: 'Powiedz, skąd i dokąd chcesz jechać' }),
      ).not.toBeInTheDocument()
    } finally {
      if (origShowModal) proto.showModal = origShowModal
      else delete proto.showModal
    }
  })

  it('counts recording elapsed seconds on the compact status pill', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      mockRoutes({ 'GET /assistant': ENABLED })
      stubMicrophone()
      render(<VoiceAssistant here={null} onPick={vi.fn()} />)
      await openOverlay()

      await userEvent.click(screen.getByRole('button', { name: 'Mów do asystenta' }))
      expect(screen.getByText('0:00')).toBeInTheDocument()

      await vi.advanceTimersByTimeAsync(4100)
      expect(screen.getByText('0:04')).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  it('renders waveform wings across all themes and sets stagger index fallback only when sibling-index() is unsupported', async () => {
    const { DesignVariantProvider } = await import('../lib/designVariants')
    const unsupportedSpy = vi.spyOn(globalThis.CSS, 'supports').mockReturnValue(false)
    try {
      for (const variant of ['krem', 'szalwia'] as const) {
        window.localStorage.setItem('gogdansk:design-variant', variant)
        mockRoutes({ 'GET /assistant': ENABLED })
        stubMicrophone()

        const view = render(
          <DesignVariantProvider>
            <VoiceAssistant here={null} onPick={vi.fn()} />
          </DesignVariantProvider>,
        )
        const overlay = await openOverlay()
        await userEvent.click(screen.getByRole('button', { name: 'Mów do asystenta' }))

        expect(overlay.querySelectorAll('.voice__wave-wing')).toHaveLength(2)
        expect(overlay.querySelectorAll('.voice__wing-bar')).toHaveLength(20)
        expect(overlay.querySelectorAll('.voice__eq-bar')).toHaveLength(0)

        const firstBar = overlay.querySelector('.voice__wing-bar') as HTMLElement
        expect(firstBar.style.getPropertyValue('--sibling-index')).toBe('1')
        view.unmount()
      }
    } finally {
      unsupportedSpy.mockRestore()
      window.localStorage.removeItem('gogdansk:design-variant')
    }

    const supportsSpy = vi.spyOn(globalThis.CSS, 'supports').mockReturnValue(true)
    try {
      const nativeView = render(
        <DesignVariantProvider>
          <VoiceAssistant here={null} onPick={vi.fn()} />
        </DesignVariantProvider>,
      )
      const nativeOverlay = await openOverlay()
      await userEvent.click(screen.getByRole('button', { name: 'Mów do asystenta' }))

      const firstBar = nativeOverlay.querySelector('.voice__wing-bar') as HTMLElement
      expect(firstBar).toBeInTheDocument()
      expect(firstBar.style.getPropertyValue('--sibling-index')).toBe('')
      nativeView.unmount()
    } finally {
      supportsSpy.mockRestore()
    }
  })
})
