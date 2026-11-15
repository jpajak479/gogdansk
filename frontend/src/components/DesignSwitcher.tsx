import { useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { DESIGN_VARIANTS, useDesignVariant, useDesignSwitcher } from '../lib/designVariants'
import type { DesignVariantId } from '../lib/designVariants'

interface Props {
  floating?: boolean
}

function StandaloneDesignSwitcher({ floating }: Props) {
  const [variant, setVariant] = useDesignVariant()
  return <DesignSwitcherView variant={variant} onSelect={setVariant} floating={floating} />
}

/** Pasek wyboru motywu graficznego aplikacji w górnej części ekranu. */
export function DesignSwitcher({ floating = false }: Props) {
  const context = useDesignSwitcher()
  if (!context) {
    return <StandaloneDesignSwitcher floating={floating} />
  }
  return (
    <DesignSwitcherView
      variant={context.variant}
      onSelect={context.setVariant}
      floating={floating}
    />
  )
}

function DesignSwitcherView({
  variant,
  onSelect,
  floating,
}: {
  variant: DesignVariantId
  onSelect: (next: DesignVariantId) => void
  floating?: boolean
}) {
  const buttonRefs = useRef<(HTMLButtonElement | null)[]>([])
  const [focusedId, setFocusedId] = useState<DesignVariantId | null>(null)
  const tabStopId = focusedId ?? variant

  const onKeyDown = (index: number, event: KeyboardEvent<HTMLButtonElement>) => {
    const count = DESIGN_VARIANTS.length
    const rtl = getComputedStyle(event.currentTarget).direction === 'rtl'
    let targetIndex: number | null = null
    if (event.key === 'ArrowRight') {
      targetIndex = (index + (rtl ? -1 : 1) + count) % count
    } else if (event.key === 'ArrowLeft') {
      targetIndex = (index + (rtl ? 1 : -1) + count) % count
    } else if (event.key === 'Home') {
      targetIndex = 0
    } else if (event.key === 'End') {
      targetIndex = count - 1
    }
    if (targetIndex === null) return
    event.preventDefault()
    const target = buttonRefs.current[targetIndex]
    target?.focus()
  }

  return (
    <div
      className={floating ? 'design-switcher design-switcher--floating' : 'design-switcher'}
      role="toolbar"
      aria-label="Styl interfejsu"
    >
      {DESIGN_VARIANTS.map((item, index) => {
        const active = item.id === variant
        return (
          <button
            key={item.id}
            ref={(el) => {
              buttonRefs.current[index] = el
            }}
            type="button"
            className="design-switcher__btn"
            data-variant={item.id}
            aria-pressed={active}
            tabIndex={item.id === tabStopId ? 0 : -1}
            title={item.description}
            onClick={() => {
              setFocusedId(item.id)
              onSelect(item.id)
            }}
            onFocus={() => setFocusedId(item.id)}
            onKeyDown={(event) => onKeyDown(index, event)}
          >
            <span className="design-switcher__dot" aria-hidden="true" />
            <span>{item.label}</span>
          </button>
        )
      })}
    </div>
  )
}
