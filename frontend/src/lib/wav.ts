/**
 * Nagranie z mikrofonu → WAV 16 kHz mono (PCM 16 bit) w base64 dla asystenta.
 *
 * MediaRecorder zapisuje WebM/Opus (Chrome) albo Ogg/Opus (Firefox), a Gemini przyjmuje pewnie WAV,
 * więc przeliczamy dźwięk w przeglądarce: 15 s mowy to ok. 480 KB.
 */

export const WAV_SAMPLE_RATE = 16_000

/** Plik WAV (nagłówek RIFF + próbki PCM 16 bit) z próbek w zakresie [-1, 1]. */
export function encodeWav(samples: Float32Array, sampleRate = WAV_SAMPLE_RATE): Uint8Array {
  const bytes = new Uint8Array(44 + samples.length * 2)
  const view = new DataView(bytes.buffer)
  const text = (offset: number, value: string) => {
    for (let i = 0; i < value.length; i += 1) view.setUint8(offset + i, value.charCodeAt(i))
  }
  text(0, 'RIFF')
  view.setUint32(4, 36 + samples.length * 2, true)
  text(8, 'WAVE')
  text(12, 'fmt ')
  view.setUint32(16, 16, true) // rozmiar bloku fmt
  view.setUint16(20, 1, true) // PCM
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * 2, true) // bajty na sekundę
  view.setUint16(32, 2, true) // bajty na próbkę
  view.setUint16(34, 16, true) // bity na próbkę
  text(36, 'data')
  view.setUint32(40, samples.length * 2, true)
  samples.forEach((sample, index) => {
    const clamped = Math.max(-1, Math.min(1, sample))
    view.setInt16(44 + index * 2, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true)
  })
  return bytes
}

export function bytesToBase64(bytes: Uint8Array): string {
  let binary = ''
  const chunk = 0x8000 // String.fromCharCode z całą tablicą przekracza limit argumentów
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk))
  }
  return btoa(binary)
}

/** Dekoduje nagranie przeglądarki, miksuje do mono i przelicza na 16 kHz. */
export async function recordingToWavBase64(blob: Blob): Promise<string> {
  const context = new AudioContext()
  try {
    const decoded = await context.decodeAudioData(await blob.arrayBuffer())
    const length = Math.max(1, Math.ceil(decoded.duration * WAV_SAMPLE_RATE))
    const offline = new OfflineAudioContext(1, length, WAV_SAMPLE_RATE)
    const source = offline.createBufferSource()
    source.buffer = decoded
    source.connect(offline.destination)
    source.start()
    const rendered = await offline.startRendering()
    return bytesToBase64(encodeWav(rendered.getChannelData(0)))
  } finally {
    void context.close()
  }
}
