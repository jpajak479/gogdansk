import { describe, expect, it } from 'vitest'
import type { RideLeg } from '../api/types'
import {
  inServiceArea,
  sameBounds,
  segmentsBounds,
  variantLines,
  variantSegments,
} from './mapGeometry'
import { place, variant } from '../test/api'

const from = place('Start', 54.3, 18.5)
const to = place('Cel', 54.4, 18.7)

function ride(overrides: Partial<RideLeg>): RideLeg {
  const base = variant().legs[1] as RideLeg
  return { ...base, ...overrides }
}

describe('variantSegments', () => {
  it('joins the walk to the first stop, the ride and the walk to the destination', () => {
    const v = variant({
      legs: [
        { type: 'walk', from_name: null, to_name: 'A', minutes: 3, seconds: 180, estimated: true },
        ride({
          board: { id: 1, name: 'A', lat: 54.31, lon: 18.51 },
          alight: { id: 2, name: 'B', lat: 54.39, lon: 18.69 },
        }),
        { type: 'walk', from_name: 'B', to_name: null, minutes: 2, seconds: 120, estimated: true },
      ],
    })

    const segments = variantSegments(v, from, to)

    expect(segments.map((s) => s.kind)).toEqual(['walk', 'tram', 'walk'])
    expect(segments[0].points).toEqual([
      [54.3, 18.5],
      [54.31, 18.51],
    ])
    expect(segments[1].points).toEqual([
      [54.31, 18.51],
      [54.39, 18.69],
    ]) // bez ścieżki: prosta wsiadanie → wysiadanie
    expect(segments[2].points).toEqual([
      [54.39, 18.69],
      [54.4, 18.7],
    ])
  })

  it('draws a ride along its stops when the path is known and links transfers by foot', () => {
    const path = [
      { id: 1, name: 'A', lat: 54.31, lon: 18.51, at: '2026-11-13T07:46:00+01:00' },
      { id: 3, name: 'C', lat: 54.35, lon: 18.6, at: '2026-11-13T07:55:00+01:00' },
      { id: 2, name: 'B', lat: 54.36, lon: 18.62, at: '2026-11-13T08:00:00+01:00' },
    ]
    const v = variant({
      legs: [
        ride({
          kind: 'bus',
          line: '122',
          path,
          board: { id: 1, name: 'A', lat: 54.31, lon: 18.51 },
          alight: { id: 2, name: 'B', lat: 54.36, lon: 18.62 },
        }),
        { type: 'walk', from_name: 'B', to_name: 'D', minutes: 1, seconds: 60, estimated: true },
        ride({
          board: { id: 4, name: 'D', lat: 54.361, lon: 18.621 },
          alight: { id: 5, name: 'E', lat: 54.38, lon: 18.65 },
        }),
      ],
    })

    const segments = variantSegments(v, from, to)

    expect(segments.map((s) => `${s.kind}:${s.line ?? ''}`)).toEqual(['bus:122', 'walk:', 'tram:6'])
    expect(segments[0].points).toHaveLength(3)
    expect(segments[1].points).toEqual([
      [54.36, 18.62],
      [54.361, 18.621],
    ])
  })

  it('prefers the street shape over stops and ignores a too short one', () => {
    const stop = { id: 1, name: 'A', lat: 54.31, lon: 18.51, at: '2026-11-13T07:46:00+01:00' }
    const board = { id: 1, name: 'A', lat: 54.31, lon: 18.51 }
    const alight = { id: 2, name: 'B', lat: 54.36, lon: 18.62 }
    const shape: [number, number][] = [
      [54.31, 18.51],
      [54.33, 18.52],
      [54.34, 18.6],
      [54.36, 18.62],
    ]
    const withShape = variantSegments(
      variant({ legs: [ride({ path: [stop, stop], shape, board, alight })] }),
      from,
      to,
    )
    expect(withShape[0].points).toEqual(shape)
    const tooShort = variantSegments(
      variant({ legs: [ride({ shape: [[54.31, 18.51]], board, alight })] }),
      from,
      to,
    )
    expect(tooShort[0].points).toEqual([
      [54.31, 18.51],
      [54.36, 18.62],
    ])
  })

  it('draws a walk along its street path when the API provides one', () => {
    const street: [number, number][] = [
      [54.3, 18.5],
      [54.301, 18.505],
      [54.31, 18.51],
    ]
    const v = variant({
      legs: [
        {
          type: 'walk',
          from_name: null,
          to_name: 'A',
          minutes: 3,
          seconds: 180,
          estimated: true,
          path: street,
          method: 'streets',
        },
        ride({ board: { id: 1, name: 'A', lat: 54.31, lon: 18.51 } }),
      ],
    })

    expect(variantSegments(v, from, to)[0].points).toEqual(street)
  })

  it('handles a walk-only variant', () => {
    const v = variant({
      legs: [
        { type: 'walk', from_name: null, to_name: null, minutes: 9, seconds: 540, estimated: true },
      ],
    })

    expect(variantSegments(v, from, to)[0].points).toEqual([
      [54.3, 18.5],
      [54.4, 18.7],
    ])
  })
})

describe('map helpers', () => {
  it('lists distinct lines of a variant, capped at ten', () => {
    const many = variant({
      legs: Array.from({ length: 12 }, (_, i) => ride({ line: String(i % 11) })),
    })

    expect(variantLines(null)).toEqual([])
    expect(variantLines(variant())).toEqual(['6'])
    expect(variantLines(many)).toHaveLength(10)
  })

  it('knows the service area', () => {
    expect(inServiceArea(54.37, 18.6)).toBe(true)
    expect(inServiceArea(52.2, 21.0)).toBe(false)
  })

  it('collects points and compares bounds', () => {
    const points = segmentsBounds(
      [
        {
          kind: 'walk',
          points: [
            [1, 2],
            [3, 4],
          ],
        },
      ],
      [[5, 6]],
    )
    expect(points).toEqual([
      [1, 2],
      [3, 4],
      [5, 6],
    ])
    const a = { south: 1, west: 2, north: 3, east: 4 }
    expect(sameBounds(a, { ...a })).toBe(true)
    expect(sameBounds(a, { ...a, east: 5 })).toBe(false)
    expect(sameBounds(a, null)).toBe(false)
    expect(sameBounds(null, null)).toBe(true)
  })
})
