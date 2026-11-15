import { useCallback, useEffect, useRef, useState } from 'react'

export const MAX_RECORDING_MS = 15_000

export type RecorderState = 'idle' | 'recording'

export function recordingSupported(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.MediaRecorder !== 'undefined' &&
    typeof navigator.mediaDevices?.getUserMedia === 'function'
  )
}

function releaseMedia(
  recorderRef: { current: MediaRecorder | null },
  timerRef: { current: number | null },
) {
  if (timerRef.current !== null) window.clearTimeout(timerRef.current)
  timerRef.current = null
  const media = recorderRef.current
  recorderRef.current = null
  if (media?.state === 'recording') {
    media.onstop = null
    media.stop()
    media.stream.getTracks().forEach((track) => track.stop())
  }
}

/**
 * Nagrywanie z mikrofonu: `start()` prosi o dostęp i nagrywa, `stop()` (albo limit 15 s) kończy nagranie
 * i przekazuje je do `onRecorded`. `cancel()` przerywa nagrywanie bez wysyłania. Mikrofon jest zwalniany zaraz po nagraniu.
 */
export function useVoiceRecorder(
  onRecorded: (blob: Blob) => void,
  onError: (message: string) => void,
) {
  const [state, setState] = useState<RecorderState>('idle')
  const recorder = useRef<MediaRecorder | null>(null)
  const timer = useRef<number | null>(null)
  // Numer sesji rośnie przy anulowaniu i odmontowaniu: spóźniony `getUserMedia` starej sesji zwalnia mikrofon.
  const generation = useRef(0)
  const pendingStart = useRef(-1)
  const callbacks = useRef({ onRecorded, onError })
  useEffect(() => {
    callbacks.current = { onRecorded, onError }
  })

  const stop = useCallback(() => {
    if (timer.current !== null) window.clearTimeout(timer.current)
    timer.current = null
    if (recorder.current?.state === 'recording') recorder.current.stop()
  }, [])

  const cancel = useCallback(() => {
    generation.current += 1
    releaseMedia(recorder, timer)
    setState('idle')
  }, [])

  const start = useCallback(async () => {
    if (recorder.current?.state === 'recording' || pendingStart.current === generation.current)
      return
    const session = generation.current
    pendingStart.current = session
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch {
      if (pendingStart.current === session) pendingStart.current = -1
      if (session === generation.current) {
        callbacks.current.onError('Brak dostępu do mikrofonu. Zezwól na mikrofon w przeglądarce.')
      }
      return
    }
    if (pendingStart.current === session) pendingStart.current = -1
    if (session !== generation.current) {
      stream.getTracks().forEach((track) => track.stop()) // okno zamknięte w trakcie prośby o zgodę
      return
    }
    const chunks: Blob[] = []
    const media = new MediaRecorder(stream)
    media.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data)
    }
    media.onstop = () => {
      stream.getTracks().forEach((track) => track.stop())
      recorder.current = null
      setState('idle')
      if (chunks.length > 0) {
        callbacks.current.onRecorded(new Blob(chunks, { type: media.mimeType }))
      } else {
        callbacks.current.onError('Nie nagrano dźwięku. Spróbuj jeszcze raz albo wpisz tekst.')
      }
    }
    recorder.current = media
    media.start()
    setState('recording')
    timer.current = window.setTimeout(stop, MAX_RECORDING_MS)
  }, [stop])

  useEffect(
    () => () => {
      generation.current += 1
      releaseMedia(recorder, timer)
    },
    [],
  )

  return { state, start, stop, cancel }
}
