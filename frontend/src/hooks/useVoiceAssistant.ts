import { useCallback, useEffect, useId, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, api } from '../api/client'
import type {
  AssistantProposal,
  AssistantReply,
  AssistantRequest,
  AssistantStatus,
} from '../api/types'
import { recordingSupported, useVoiceRecorder } from './useVoiceRecorder'
import { recordingToWavBase64 } from '../lib/wav'

export const DEMO_URL = 'https://jpvibes.pl/gogdansk/'
export const DISABLED_FALLBACK =
  'Asystent głosowy nie działa w tej wersji: wymaga własnego klucza Google, którego nie ma w repozytorium. Zapraszamy na jpvibes.pl/gogdansk, gdzie jest wdrożony i włączony. Aby uruchomić go lokalnie, ustaw w backend/.env klucz GEMINI_API_KEY albo tryb Vertex AI (GEMINI_AUTH=gcloud lub service_account, GOOGLE_CLOUD_PROJECT); wzór w backend/.env.example, potem uruchom API ponownie.'
export const UNSUPPORTED_AUDIO =
  'Ta przeglądarka nie nagrywa dźwięku. Wpisz, dokąd chcesz jechać, w polu poniżej.'

export interface UseVoiceAssistantOptions {
  /** Lokalizacja użytkownika (tylko gdy ją udostępnił); asystent wybiera wtedy najbliższe miejsca. */
  here: readonly [number, number] | null
  onPick: (proposal: AssistantProposal) => void
  onOpenChange?: (open: boolean) => void
}

/** Stan i logika asystenta głosowego współdzielone między przyciskiem w nagłówku a nakładką w panelu. */
export function useVoiceAssistant({ here, onPick, onOpenChange }: UseVoiceAssistantOptions) {
  const panelId = useId()
  const titleId = useId()
  const hintId = useId()
  const inputId = useId()
  const [open, setOpen] = useState(false)
  const [status, setStatus] = useState<AssistantStatus | null>(null)
  const [thinking, setThinking] = useState(false)
  const [reply, setReply] = useState<AssistantReply | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [text, setText] = useState('')
  const pending = useRef<AbortController | null>(null)
  const activeSession = useRef(true)

  useEffect(() => {
    const controller = new AbortController()
    api
      .assistantStatus(controller.signal)
      .then(setStatus)
      .catch(() => undefined) // bez statusu i tak spróbujemy; błąd pokaże odpowiedź serwera
    return () => {
      controller.abort()
      pending.current?.abort()
    }
  }, [])

  const disabled = status?.enabled === false

  const send = useCallback(
    (body: AssistantRequest) => {
      pending.current?.abort()
      const controller = new AbortController()
      pending.current = controller
      const previous =
        reply?.kind === 'question' && reply.question
          ? { heard: reply.heard, question: reply.question }
          : undefined
      setThinking(true)
      setError(null)
      setNotice(null)
      api
        .askAssistant(
          { ...body, previous, here: here ? { lat: here[0], lon: here[1] } : undefined },
          controller.signal,
        )
        .then((data) => {
          if (controller.signal.aborted) return
          setReply(data)
          setThinking(false)
        })
        .catch((failure: unknown) => {
          if (controller.signal.aborted) return
          setThinking(false)
          if (failure instanceof ApiError && failure.code === 'assistant_disabled') {
            setStatus((current) => ({
              provider: 'gemini',
              demo_url: current?.demo_url ?? null,
              enabled: false,
            }))
            setNotice(failure.message)
            return
          }
          setError(failure instanceof ApiError ? failure.message : 'Asystent nie odpowiedział.')
        })
    },
    [here, reply],
  )

  const onRecorded = useCallback(
    (blob: Blob) => {
      activeSession.current = true
      setThinking(true)
      recordingToWavBase64(blob)
        .then((audio) => {
          if (!activeSession.current) return
          send({ audio_base64: audio, mime_type: 'audio/wav' })
        })
        .catch(() => {
          if (!activeSession.current) return
          setThinking(false)
          setError('Nie udało się odczytać nagrania. Spróbuj jeszcze raz albo wpisz tekst.')
        })
    },
    [send],
  )
  const recorder = useVoiceRecorder(onRecorded, setError)
  const recording = recorder.state === 'recording'

  const resetPendingInteraction = useCallback(() => {
    activeSession.current = false
    pending.current?.abort()
    pending.current = null
    recorder.cancel()
    setThinking(false)
  }, [recorder])

  const openPanel = useCallback(() => {
    activeSession.current = true
    setError(null)
    setNotice(null)
    setOpen(true)
    onOpenChange?.(true)
  }, [onOpenChange])

  const closePanel = useCallback(() => {
    resetPendingInteraction()
    setOpen(false)
    onOpenChange?.(false)
  }, [onOpenChange, resetPendingInteraction])

  const toggle = useCallback(() => {
    if (open) closePanel()
    else openPanel()
  }, [closePanel, open, openPanel])

  useEffect(() => {
    if (!open) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      event.preventDefault()
      closePanel()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [closePanel, open])

  const onMic = () => {
    if (disabled) {
      setNotice(DISABLED_FALLBACK)
      return
    }
    if (!recordingSupported()) {
      setNotice(UNSUPPORTED_AUDIO)
      return
    }
    if (recording) recorder.stop()
    else {
      activeSession.current = true
      setError(null)
      setNotice(null)
      void recorder.start()
    }
  }

  const submitText = useCallback(
    (raw: string) => {
      const value = raw.trim()
      if (!value) return
      if (disabled) {
        setNotice(DISABLED_FALLBACK)
        return
      }
      setText('')
      activeSession.current = true
      send({ text: value })
    },
    [disabled, send],
  )

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    submitText(text)
  }

  const cancelSearch = useCallback(() => {
    resetPendingInteraction()
  }, [resetPendingInteraction])

  const pick = (proposal: AssistantProposal) => {
    onPick(proposal)
    setReply(null)
    closePanel()
  }

  return {
    panelId,
    titleId,
    hintId,
    inputId,
    open,
    status,
    disabled,
    thinking,
    recording,
    reply,
    error,
    notice,
    text,
    setText,
    openPanel,
    closePanel,
    toggle,
    onMic,
    onSubmit,
    submitText,
    send,
    cancelSearch,
    pick,
  }
}

export type VoiceAssistantController = ReturnType<typeof useVoiceAssistant>
