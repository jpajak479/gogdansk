import { useEffect, useRef, useState } from 'react'
import type { CSSProperties } from 'react'
import brandMarkUrl from '../assets/gogdansk-logo.webp'
import { DEMO_URL, useVoiceAssistant } from '../hooks/useVoiceAssistant'
import type { UseVoiceAssistantOptions, VoiceAssistantController } from '../hooks/useVoiceAssistant'
import { proposalSummary } from '../lib/assistant'
import { placesText } from '../lib/routeText'

const SUGGESTED_QUERIES = [
  'Z Gdańska Głównego na Brzeźno',
  'Kiedy tramwaj z Oliwy do centrum?',
  'Spod Galerii Bałtyckiej na Zaspa SKM',
] as const

const WAVE_WING_BAR_HEIGHTS = [12, 24, 38, 54, 42, 26, 36, 22, 12, 6] as const

function MicIcon({ size = 20, filled = false }: { size?: number; filled?: boolean }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect x="9" y="3" width="6" height="11" rx="3" fill={filled ? 'currentColor' : 'none'} />
      <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M8.5 21h7" />
    </svg>
  )
}

/** Symetryczne skrzydło fali dźwiękowej wyświetlane po bokach mikrofonu podczas nagrywania. */
function RecordingWaveWing({ side }: { side: 'left' | 'right' }) {
  const wingRef = useRef<HTMLSpanElement | null>(null)

  useEffect(() => {
    const el = wingRef.current
    if (!el || globalThis.CSS.supports('animation-delay: calc(sibling-index() * 0.1s)')) return
    Array.from(el.children).forEach((child, index) => {
      ;(child as HTMLElement).style.setProperty('--sibling-index', String(index + 1))
    })
  }, [])

  return (
    <span ref={wingRef} className={`voice__wave-wing voice__wave-wing--${side}`} aria-hidden="true">
      {WAVE_WING_BAR_HEIGHTS.map((height, index) => (
        <span
          key={index}
          className="voice__wing-bar"
          style={{ '--bar-h': `${height}px` } as CSSProperties}
        />
      ))}
    </span>
  )
}

function formatElapsed(totalSeconds: number) {
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  return `${minutes}:${String(seconds).padStart(2, '0')}`
}

/** Szklana pigułka statusu z pulsującą kropką REC i zegarem czasu trwania nagrania. */
function RecordingStatus() {
  const [elapsed, setElapsed] = useState(0)

  useEffect(() => {
    const startedAt = Date.now()
    const timer = window.setInterval(() => {
      setElapsed(Math.floor((Date.now() - startedAt) / 1000))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [])

  return (
    <p className="voice-overlay__status" role="status">
      <span className="voice-overlay__dot" aria-hidden="true" />
      <span className="voice-overlay__timer" aria-hidden="true">
        {formatElapsed(elapsed)}
      </span>
      <span className="voice-overlay__status-text">Nagrywam... Kliknij, aby zakończyć</span>
    </p>
  )
}

function CloseIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      width="18"
      height="18"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.1"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <path d="M6 6l12 12M18 6L6 18" />
    </svg>
  )
}

function LockIcon() {
  return (
    <svg
      className="voice__hint-icon"
      viewBox="0 0 24 24"
      width="14"
      height="14"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect x="4" y="11" width="16" height="10" rx="2.5" />
      <path d="M8 11V7.5a4 4 0 0 1 8 0V11" />
    </svg>
  )
}

function SparkleIcon() {
  return (
    <svg
      className="voice__chip-icon"
      viewBox="0 0 24 24"
      width="14"
      height="14"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3Z" />
      <path d="M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15Z" />
    </svg>
  )
}

/** Przycisk mikrofonu w nagłówku obok linków „Mapa | Moje trasy”. */
export function VoiceTrigger({ assistant }: { assistant: VoiceAssistantController }) {
  const triggerRef = useRef<HTMLButtonElement | null>(null)
  const wasOpen = useRef(false)

  useEffect(() => {
    if (wasOpen.current && !assistant.open) {
      triggerRef.current?.focus()
    }
    wasOpen.current = assistant.open
  }, [assistant.open])

  return (
    <button
      ref={triggerRef}
      type="button"
      className="voice-trigger"
      aria-label={assistant.open ? 'Zamknij asystenta głosowego' : 'Otwórz asystenta głosowego'}
      title="Asystent głosowy"
      aria-expanded={assistant.open}
      aria-controls={assistant.open ? assistant.panelId : undefined}
      onClick={assistant.toggle}
    >
      <MicIcon size={20} />
    </button>
  )
}

/** Nakładka asystenta głosowego i tekstowego osadzona w oknie planera (Dark Glassmorphism). */
export function VoicePanel({ assistant }: { assistant: VoiceAssistantController }) {
  const {
    panelId,
    titleId,
    hintId,
    inputId,
    thinking,
    recording,
    status,
    disabled,
    reply,
    error,
    notice,
    text,
    setText,
    closePanel,
    onMic,
    onSubmit,
    submitText,
    cancelSearch,
    pick,
  } = assistant

  const showSuggestions = !recording && !reply && !error && !notice

  const micBtnRef = useRef<HTMLButtonElement | null>(null)

  useEffect(() => {
    micBtnRef.current?.focus()
  }, [])

  const handleCancel = () => {
    cancelSearch()
    window.requestAnimationFrame(() => micBtnRef.current?.focus())
  }

  const overlayClass = [
    'voice-overlay',
    'scroller',
    recording && !thinking ? 'voice-overlay--recording' : '',
    thinking ? 'voice-overlay--searching' : '',
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <section id={panelId} className={overlayClass} aria-labelledby={titleId}>
      <div className="voice-overlay__inner">
        <div className="voice-overlay__head">
          <h2 id={titleId} className="voice-overlay__title">
            Powiedz, skąd i dokąd chcesz jechać
          </h2>
          <button
            type="button"
            className="voice-overlay__close"
            aria-label="Zamknij okno asystenta"
            onClick={closePanel}
          >
            <CloseIcon />
          </button>
        </div>

        <div className="voice-overlay__body">
          {thinking ? (
            <div className="voice-searching" role="status" aria-live="polite">
              <div className="voice-searching__halo">
                <img
                  className="voice-searching__logo"
                  src={brandMarkUrl}
                  width={72}
                  height={72}
                  alt=""
                  aria-hidden="true"
                />
              </div>
              <p className="voice-searching__title">GoGdańsk szuka dla Ciebie najlepszej trasy</p>
              <p className="voice-searching__sub">Proszę czekać…</p>
              <progress
                className="voice__progress"
                aria-label="GoGdańsk szuka dla Ciebie najlepszej trasy. Proszę czekać."
              />
              <button
                type="button"
                className="button button--ghost voice-searching__cancel"
                onClick={handleCancel}
              >
                Anuluj szukanie
              </button>
            </div>
          ) : (
            <>
              <div className="voice__mic-stage">
                <div className="voice__mic-row">
                  {recording && <RecordingWaveWing side="left" />}
                  <div
                    className={
                      recording ? 'voice__mic-wrap voice__mic-wrap--recording' : 'voice__mic-wrap'
                    }
                  >
                    <span className="voice__halo" aria-hidden="true" />
                    <span className="voice__wave-ring voice__wave-ring--1" aria-hidden="true" />
                    <span className="voice__wave-ring voice__wave-ring--2" aria-hidden="true" />
                    <button
                      ref={micBtnRef}
                      type="button"
                      className={recording ? 'voice__mic voice__mic--recording' : 'voice__mic'}
                      aria-label={recording ? 'Zatrzymaj i wyślij' : 'Mów do asystenta'}
                      title={recording ? 'Zatrzymaj i wyślij' : 'Mów do asystenta'}
                      aria-pressed={recording}
                      aria-describedby={hintId}
                      onClick={onMic}
                    >
                      <MicIcon size={32} filled={recording} />
                    </button>
                  </div>
                  {recording && <RecordingWaveWing side="right" />}
                </div>
                {recording ? (
                  <RecordingStatus />
                ) : (
                  <p className="voice__mic-caption">Kliknij mikrofon i mów</p>
                )}
              </div>

              <div className="voice__search-group">
                <form className="voice__text" onSubmit={onSubmit}>
                  <label htmlFor={inputId} className="sr-only">
                    Napisz do asystenta
                  </label>
                  <input
                    id={inputId}
                    name="assistantQuery"
                    type="text"
                    autoComplete="off"
                    enterKeyHint="search"
                    value={text}
                    maxLength={300}
                    placeholder="Np. z Wrzeszcza na Jelitkowo..."
                    onChange={(event) => setText(event.target.value)}
                  />
                  <button type="submit" className="button button--ghost" disabled={!text.trim()}>
                    Zapytaj
                  </button>
                </form>

                <p id={hintId} className="voice__hint">
                  <LockIcon />
                  <span>Nagranie albo tekst trafia do Google Gemini dopiero po kliknięciu.</span>
                </p>
              </div>

              <div className="voice__result" aria-live="polite">
                {reply && (
                  <>
                    {reply.heard && (
                      <p className="voice__heard">
                        <span className="voice__heard-label">Usłyszałem:</span> „{reply.heard}”
                      </p>
                    )}
                    <p className="voice__message">{reply.message}</p>
                    {reply.kind === 'question' && reply.options.length > 0 && (
                      <div className="voice__options">
                        {reply.options.map((option) => (
                          <button
                            key={option}
                            type="button"
                            className="button button--ghost"
                            onClick={() => submitText(option)}
                          >
                            {option}
                          </button>
                        ))}
                      </div>
                    )}
                    {reply.kind === 'proposals' && (
                      <ul className="voice__proposals">
                        {reply.proposals.map((proposal, index) => (
                          <li key={`${placesText(proposal)}-${proposal.label}-${index}`}>
                            <button
                              type="button"
                              className="voice__proposal"
                              onClick={() => pick(proposal)}
                            >
                              <span className="voice__proposal-title">{proposal.label}</span>
                              <span className="voice__proposal-route">{placesText(proposal)}</span>
                              <span className="voice__proposal-meta">
                                {proposalSummary(proposal)}
                              </span>
                              {proposal.reason && (
                                <span className="voice__proposal-reason">{proposal.reason}</span>
                              )}
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                  </>
                )}
              </div>

              {error && (
                <p className="notice notice--error" role="alert">
                  {error}
                </p>
              )}
              {notice && (
                <div className="notice" role="status">
                  <p>{notice}</p>
                  {disabled && (
                    <p>
                      <a
                        href={status?.demo_url ?? DEMO_URL}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        Wypróbuj asystenta w wersji online
                      </a>
                    </p>
                  )}
                </div>
              )}

              {showSuggestions && (
                <div className="voice__suggestions">
                  <p id={`${panelId}-suggestions`} className="voice__suggestions-label">
                    Przykładowe zapytania
                  </p>
                  <ul className="voice__chips" aria-labelledby={`${panelId}-suggestions`}>
                    {SUGGESTED_QUERIES.map((query) => (
                      <li key={query}>
                        <button
                          type="button"
                          className="voice__chip"
                          onClick={() => submitText(query)}
                        >
                          <SparkleIcon />
                          <span>{query}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </section>
  )
}

/** Samodzielny wariant asystenta (np. do osadzenia poza panelem mapy lub w testach). */
export function VoiceAssistant({ here, onPick, onOpenChange }: UseVoiceAssistantOptions) {
  const assistant = useVoiceAssistant({ here, onPick, onOpenChange })
  return (
    <>
      <VoiceTrigger assistant={assistant} />
      {assistant.open && <VoicePanel assistant={assistant} />}
    </>
  )
}
