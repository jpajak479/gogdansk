import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  DESIGN_STORAGE_KEY,
  DesignVariantProvider,
  initDesignVariant,
  useCurrentDesignVariant,
} from '../lib/designVariants'
import { DesignSwitcher } from './DesignSwitcher'

function CurrentVariantBadge() {
  const current = useCurrentDesignVariant()
  return <output data-testid="current-variant">{current}</output>
}

describe('DesignSwitcher & designVariants', () => {
  beforeEach(() => {
    window.localStorage.clear()
    window.history.replaceState(null, '', '/')
    delete document.documentElement.dataset.design
  })

  afterEach(() => {
    window.localStorage.clear()
    window.history.replaceState(null, '', '/')
    delete document.documentElement.dataset.design
  })

  it('defaults to Szałwia when no query param or stored variant exists', () => {
    expect(initDesignVariant()).toBe('szalwia')
    expect(document.documentElement.dataset.design).toBe('szalwia')

    render(<DesignSwitcher />)
    expect(screen.getByRole('button', { name: 'Szałwia', pressed: true })).toHaveAttribute(
      'tabindex',
      '0',
    )
    expect(screen.queryByRole('button', { name: 'Karbon' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Krem', pressed: false })).toHaveAttribute(
      'tabindex',
      '-1',
    )
    expect(screen.getByRole('button', { name: 'Grafit', pressed: false })).toHaveAttribute(
      'tabindex',
      '-1',
    )
  })

  it('switches themes on click, updates dataset & localStorage, and keeps all 3 themes selectable', () => {
    render(<DesignSwitcher floating />)

    const toolbar = screen.getByRole('toolbar', { name: 'Styl interfejsu' })
    expect(toolbar).toHaveClass('design-switcher', 'design-switcher--floating')

    for (const [label, id] of [
      ['Krem', 'krem'],
      ['Szałwia', 'szalwia'],
      ['Grafit', 'v8'],
    ] as const) {
      fireEvent.click(screen.getByRole('button', { name: label }))
      expect(document.documentElement.dataset.design).toBe(id)
      expect(window.localStorage.getItem(DESIGN_STORAGE_KEY)).toBe(id)
      expect(screen.getByRole('button', { name: label, pressed: true })).toBeInTheDocument()
    }
  })

  it('honors valid ?design= query parameter and keeps URL synced on subsequent switch', () => {
    window.history.replaceState(null, '', '/?design=krem#/trasy')

    expect(initDesignVariant()).toBe('krem')
    render(<DesignSwitcher />)
    expect(screen.getByRole('button', { name: 'Krem', pressed: true })).toBeInTheDocument()
    expect(window.localStorage.getItem(DESIGN_STORAGE_KEY)).toBe('krem')

    fireEvent.click(screen.getByRole('button', { name: 'Szałwia' }))
    expect(window.location.search).toBe('?design=szalwia')
    expect(document.documentElement.dataset.design).toBe('szalwia')
  })

  it('falls back cleanly to Grafit (v8) for removed karbon, stale localStorage, or unknown ?design= values', () => {
    window.localStorage.setItem(DESIGN_STORAGE_KEY, 'karbon')
    window.history.replaceState(null, '', '/?design=karbon')

    expect(initDesignVariant()).toBe('szalwia')
    expect(document.documentElement.dataset.design).toBe('szalwia')

    window.localStorage.setItem(DESIGN_STORAGE_KEY, 'v7')
    window.history.replaceState(null, '', '/?design=nieznany')

    expect(initDesignVariant()).toBe('szalwia')
    expect(document.documentElement.dataset.design).toBe('szalwia')
  })

  it('updates roving tabindex across horizontal Arrow/Home/End navigation without hijacking vertical arrows', () => {
    render(<DesignSwitcher />)

    const grafit = screen.getByRole('button', { name: 'Grafit' })
    const krem = screen.getByRole('button', { name: 'Krem' })
    const szalwia = screen.getByRole('button', { name: 'Szałwia' })

    grafit.focus()
    fireEvent.keyDown(grafit, { key: 'ArrowRight' })
    expect(krem).toHaveFocus()
    expect(krem).toHaveAttribute('tabindex', '0')
    expect(grafit).toHaveAttribute('tabindex', '-1')

    fireEvent.keyDown(krem, { key: 'ArrowDown' })
    expect(krem).toHaveFocus()

    fireEvent.keyDown(krem, { key: 'End' })
    expect(szalwia).toHaveFocus()
    expect(szalwia).toHaveAttribute('tabindex', '0')

    fireEvent.keyDown(szalwia, { key: 'ArrowRight' })
    expect(grafit).toHaveFocus()

    fireEvent.keyDown(grafit, { key: 'ArrowLeft' })
    expect(szalwia).toHaveFocus()

    fireEvent.keyDown(szalwia, { key: 'Home' })
    expect(grafit).toHaveFocus()
  })

  it('synchronizes DesignVariantProvider consumers and tolerates restricted storage', () => {
    const getSpy = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new DOMException('Blocked', 'SecurityError')
    })
    const setSpy = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('Quota exceeded', 'QuotaExceededError')
    })

    try {
      render(
        <DesignVariantProvider>
          <DesignSwitcher />
          <CurrentVariantBadge />
        </DesignVariantProvider>,
      )

      expect(screen.getByTestId('current-variant')).toHaveTextContent('szalwia')
      fireEvent.click(screen.getByRole('button', { name: 'Grafit' }))
      expect(screen.getByTestId('current-variant')).toHaveTextContent('v8')
      expect(document.documentElement.dataset.design).toBe('v8')
    } finally {
      getSpy.mockRestore()
      setSpy.mockRestore()
    }
  })
})
