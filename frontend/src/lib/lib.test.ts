import { renderHook, act } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { getClientId } from './clientId'
import { NOW, resolveDepartAt } from './departure'
import { matchRoute, pageTitle, useHashRoute } from './router'
import { formatClock, formatDay, formatDuration, minutesBetween, toLocalInputValue } from './time'
import { validateRoute } from './validation'
import { findBaseline, hasMissedTransfer, pickRecommended, transfersText } from './variants'
import { createLimiter } from './limiter'
import { placesText, routeSubtitle } from './routeText'
import { bytesToBase64, encodeWav, recordingToWavBase64 } from './wav'
import { useAsync } from '../hooks/useAsync'
import type { RideLeg } from '../api/types'
import { place, variant } from '../test/api'

describe('page title', () => {
  it.each([
    ['/', 'GoGdańsk'],
    ['/trasy', 'Moje trasy · GoGdańsk'],
    ['/trasy/nowa', 'Nowa trasa · GoGdańsk'],
    ['/trasy/3', 'Trasa · GoGdańsk'],
    ['/trasy/3/edytuj', 'Edycja trasy · GoGdańsk'],
    ['/cos', 'Nie znaleziono · GoGdańsk'],
  ])('%s → %s', (path, title) => {
    expect(pageTitle(path)).toBe(title)
  })
})

describe('route text', () => {
  const ends = { origin: place('Dom', 54.3, 18.6), destination: place('Praca', 54.4, 18.5) }

  it('joins the places with an arrow, including an optional intermediate via point', () => {
    expect(placesText(ends)).toBe('Dom → Praca')
    expect(placesText({ ...ends, via: place('Wrzeszcz', 54.38, 18.6) })).toBe(
      'Dom → Wrzeszcz → Praca',
    )
  })

  it('hides the subtitle when it would repeat the name', () => {
    expect(routeSubtitle({ ...ends, name: ' Dom → Praca ' })).toBeNull()
    expect(routeSubtitle({ ...ends, name: 'Codziennie' })).toBe('Dom → Praca')
  })
})

describe('time', () => {
  it('formats the clock in Warsaw time regardless of the offset in the string', () => {
    expect(formatClock('2026-11-13T09:06:00Z')).toBe('10:06')
    expect(formatClock('2026-11-13T10:06:00+01:00')).toBe('10:06')
    expect(formatClock('2026-11-14T00:05:00+01:00')).toBe('00:05')
  })

  it('formats durations and differences', () => {
    expect(formatDuration(39)).toBe('39 min')
    expect(formatDuration(65)).toBe('1 h 05 min')
    expect(minutesBetween('2026-11-13T07:42:00+01:00', '2026-11-13T07:55:00+01:00')).toBe(13)
  })

  it('names the day in Polish', () => {
    expect(formatDay('2026-11-13T10:00:00+01:00')).toContain('piątek')
  })

  it('builds a datetime-local value in Warsaw time', () => {
    expect(toLocalInputValue(new Date('2026-11-13T09:06:00Z'))).toBe('2026-11-13T10:06')
  })
})

describe('departure choice', () => {
  it('omits the time for "now", shifts for "in 15 minutes" and passes the custom value through', () => {
    const now = Date.parse('2026-11-13T09:00:00Z')
    expect(resolveDepartAt(NOW, now)).toBeUndefined()
    expect(resolveDepartAt({ mode: 'in15', custom: '' }, now)).toBe('2026-11-13T09:15:00.000Z')
    expect(resolveDepartAt({ mode: 'custom', custom: '2026-11-16T08:00' }, now)).toBe(
      '2026-11-16T08:00',
    )
    expect(resolveDepartAt({ mode: 'custom', custom: '' }, now)).toBeUndefined()
  })
})

describe('validateRoute', () => {
  const a = place('A', 54.1, 18.1)
  const b = place('B', 54.2, 18.2)

  it('accepts a complete route', () => {
    expect(validateRoute('Dom → Praca', a, b)).toEqual({})
  })

  it('reports each missing piece', () => {
    expect(validateRoute('  ', null, null)).toEqual({
      name: expect.stringContaining('nazwę'),
      origin: expect.stringContaining('startowy'),
      destination: expect.stringContaining('docelowy'),
    })
  })

  it('rejects a too long name and identical places', () => {
    expect(validateRoute('x'.repeat(81), a, b).name).toContain('80')
    expect(validateRoute('Trasa', a, { ...a, label: 'Inna nazwa' }).destination).toContain(
      'różnymi',
    )
    expect(validateRoute('Trasa', a, b, { ...a, label: 'Punkt C' }).via).toContain('Punkt pośredni')
    expect(validateRoute('Trasa', a, b, { ...b, label: 'Punkt C' }).via).toContain('Punkt pośredni')
  })
})

describe('router', () => {
  afterEach(() => {
    window.location.hash = ''
  })

  it('matches patterns with parameters', () => {
    expect(matchRoute('/trasy/12', '/trasy/:id')).toEqual({ id: '12' })
    expect(matchRoute('/trasy/12/edytuj', '/trasy/:id/edytuj')).toEqual({ id: '12' })
    expect(matchRoute('/trasy/a%20b', '/trasy/:id')).toEqual({ id: 'a b' })
    expect(matchRoute('/szukaj', '/trasy/:id')).toBeNull()
    expect(matchRoute('/trasy/12/inne', '/trasy/:id/edytuj')).toBeNull()
    expect(matchRoute('/', '/')).toEqual({})
  })

  it('follows the hash and navigates', () => {
    const { result } = renderHook(() => useHashRoute())
    expect(result.current.path).toBe('/')

    act(() => result.current.navigate('/szukaj'))
    act(() => {
      window.dispatchEvent(new HashChangeEvent('hashchange'))
    })

    expect(result.current.path).toBe('/szukaj')
  })
})

describe('client id', () => {
  afterEach(() => {
    localStorage.clear()
    vi.restoreAllMocks()
  })

  it('creates a UUID once and reuses it', () => {
    const first = getClientId()

    expect(first).toMatch(/^[0-9a-f-]{36}$/)
    expect(getClientId()).toBe(first)
  })

  it('still returns an id when local storage is blocked', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked')
    })

    expect(getClientId()).toMatch(/^[0-9a-f-]{36}$/)
  })
})

describe('variants helpers', () => {
  it('recommends the later departure first, then the earliest arrival, then the first', () => {
    const later = variant({ labels: ['leave_later'] })
    const earliest = variant({ labels: ['earliest_arrival'] })
    const plain = variant({ labels: [] })

    expect(pickRecommended([earliest, later])).toBe(later)
    expect(pickRecommended([plain, earliest])).toBe(earliest)
    expect(pickRecommended([plain])).toBe(plain)
    expect(pickRecommended([])).toBeUndefined()
  })

  it('finds the baseline and pluralises transfers', () => {
    const base = variant({ labels: ['baseline'] })

    expect(findBaseline([variant(), base])).toBe(base)
    expect(findBaseline([variant()])).toBeUndefined()
    expect([0, 1, 2].map(transfersText)).toEqual(['bez przesiadek', '1 przesiadka', '2 przesiadki'])
  })
})

describe('recommendation with broken transfers', () => {
  const broken = () => {
    const base = variant({ labels: ['leave_later'] })
    const ride = { ...(base.legs[1] as RideLeg), transfer_missed: true }
    return variant({ labels: ['leave_later'], legs: [base.legs[0], ride] })
  }

  it('does not recommend a variant with a broken transfer while another one works', () => {
    const working = variant({ labels: ['earliest_arrival'] })

    expect(pickRecommended([broken(), working])).toBe(working)
  })

  it('falls back to the broken variants when none works', () => {
    const only = broken()

    expect(pickRecommended([only])).toBe(only)
    expect(hasMissedTransfer(only)).toBe(true)
    expect(hasMissedTransfer(variant())).toBe(false)
  })
})

describe('limiter', () => {
  it('never runs more tasks at once than allowed and finishes them all', async () => {
    const limit = createLimiter(2)
    let running = 0
    let peak = 0
    const task = async () => {
      running += 1
      peak = Math.max(peak, running)
      await new Promise((resolve) => setTimeout(resolve, 10))
      running -= 1
      return 'ok'
    }

    const results = await Promise.all(Array.from({ length: 6 }, () => limit(task)))

    expect(results).toEqual(Array(6).fill('ok'))
    expect(peak).toBe(2)
  })

  it('keeps going after a failing task', async () => {
    const limit = createLimiter(1)

    await expect(limit(() => Promise.reject(new Error('x')))).rejects.toThrow('x')

    await expect(limit(async () => 'dalej')).resolves.toBe('dalej')
  })
})

describe('useAsync', () => {
  it('ignores a slow answer to an outdated request', async () => {
    const pending: Record<string, (value: string) => void> = {}
    const load = (key: string) => () => new Promise<string>((resolve) => (pending[key] = resolve))
    const { result, rerender } = renderHook(({ key }) => useAsync(load(key), [key]), {
      initialProps: { key: 'old' },
    })

    rerender({ key: 'new' })
    await act(async () => pending.new('nowa'))
    await act(async () => pending.old('stara'))

    expect(result.current.data).toBe('nowa')
  })
})

describe('encodeWav', () => {
  it('writes a 16-bit mono PCM header and clamps samples', () => {
    const bytes = encodeWav(new Float32Array([0, 1, -1, 2]), 16_000)
    const view = new DataView(bytes.buffer)
    const text = (from: number) => String.fromCharCode(...bytes.subarray(from, from + 4))

    expect(bytes.length).toBe(44 + 8)
    expect([text(0), text(8), text(12), text(36)]).toEqual(['RIFF', 'WAVE', 'fmt ', 'data'])
    expect(view.getUint32(4, true)).toBe(36 + 8)
    expect(view.getUint16(22, true)).toBe(1)
    expect(view.getUint32(24, true)).toBe(16_000)
    expect(view.getUint16(34, true)).toBe(16)
    expect(view.getUint32(40, true)).toBe(8)
    expect([0, 1, 2, 3].map((i) => view.getInt16(44 + i * 2, true))).toEqual([
      0, 32767, -32768, 32767,
    ])
  })

  it('encodes bytes to base64 in chunks', () => {
    expect(bytesToBase64(new TextEncoder().encode('ABC'))).toBe('QUJD')
    expect(bytesToBase64(new Uint8Array(70_000)).length).toBe(Math.ceil(70_000 / 3) * 4)
  })

  it('resamples a recording to 16 kHz mono before encoding', async () => {
    const close = vi.fn(async () => undefined)
    const decoded = { duration: 0.5 }
    const started = vi.fn()
    class FakeContext {
      decodeAudioData = vi.fn(async () => decoded)
      close = close
    }
    const created: number[][] = []
    class FakeOffline {
      destination = {}
      constructor(channels: number, length: number, rate: number) {
        created.push([channels, length, rate])
      }
      createBufferSource() {
        return { buffer: null, connect: vi.fn(), start: started }
      }
      startRendering = async () => ({ getChannelData: () => new Float32Array([0.5]) })
    }
    vi.stubGlobal('AudioContext', FakeContext)
    vi.stubGlobal('OfflineAudioContext', FakeOffline)

    const base64 = await recordingToWavBase64(new Blob(['x']))

    expect(created).toEqual([[1, 8000, 16_000]])
    expect(started).toHaveBeenCalled()
    expect(close).toHaveBeenCalled()
    expect(atob(base64).slice(0, 4)).toBe('RIFF')
    vi.unstubAllGlobals()
  })
})
