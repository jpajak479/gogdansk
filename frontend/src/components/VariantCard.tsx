import { useId, useState } from 'react'
import type { Leg, Variant, WalkLeg } from '../api/types'
import { formatClock, formatDuration, minutesBetween } from '../lib/time'
import { LABEL_TEXT, SOURCE_TEXT, hasMissedTransfer, transfersText } from '../lib/variants'
import { LineBadge } from './LineBadge'

function WalkStepIcon() {
  return (
    <svg
      viewBox="0 0 16 16"
      width="13"
      height="13"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx="8.5" cy="2.8" r="1.4" />
      <path d="M6.2 6.5 8 5.2l2.2 1.5 1.3 2.1M7.8 5.4l-.8 4.1 2.5 1.8.8 3.2M7 9.5l-2 4" />
    </svg>
  )
}

function legMinutes(leg: Leg): number {
  if (leg.type === 'walk') return Math.max(1, leg.minutes)
  return Math.max(1, minutesBetween(leg.departs_at, leg.arrives_at))
}

function SourceChip({ source }: { source: keyof typeof SOURCE_TEXT }) {
  const text = SOURCE_TEXT[source]
  return (
    <span className={`chip chip--source chip--${source}`} title={text.title}>
      {text.short}
    </span>
  )
}

function walkEstimateText(method: WalkLeg['method']): string {
  if (method === 'streets') return '(szacunek po ulicach)'
  if (method === 'straight_line') return '(szacunek w linii prostej)'
  return '(szacunek)'
}

function LegRow({ leg }: { leg: Leg }) {
  if (leg.type === 'walk') {
    const target = leg.to_name ? `do przystanku ${leg.to_name}` : 'do celu'
    return (
      <li className="leg leg--walk">
        <span className="leg__dot" aria-hidden="true" />
        <div className="leg__content">
          Pieszo ok. {leg.minutes} min {target}{' '}
          <span className="muted">{walkEstimateText(leg.method)}</span>
        </div>
      </li>
    )
  }
  const delayMin = leg.delay_seconds ? Math.round(leg.delay_seconds / 60) : 0
  return (
    <li className={`leg leg--ride leg--${leg.kind}`}>
      <span className="leg__dot" aria-hidden="true" />
      <div className="leg__content">
        <div className="leg__head">
          <LineBadge line={leg.line} kind={leg.kind} />
          <span>w kierunku {leg.headsign || '—'}</span>
          <SourceChip source={leg.source} />
          {delayMin !== 0 ? (
            <span className="chip chip--delay">{delayMin > 0 ? `+${delayMin}` : delayMin} min</span>
          ) : null}
        </div>
        <div className="leg__stops">
          <span className="time">{formatClock(leg.departs_at)}</span> {leg.board.name}
          <span aria-hidden="true"> → </span>
          <span className="sr-only"> do </span>
          <span className="time">{formatClock(leg.arrives_at)}</span> {leg.alight.name}
          {leg.arrival_source !== 'scheduled' && leg.arrival_source !== leg.source && (
            <>
              {' '}
              <SourceChip source={leg.arrival_source} />
            </>
          )}
          {leg.rule_minutes > 0 && leg.arrival_source !== 'user_rule' && (
            <>
              {' '}
              <SourceChip source="user_rule" />
            </>
          )}
        </div>
        {leg.transfer_missed && (
          <div className="leg__warning leg__warning--missed">
            <span role="img" aria-label="Uwaga">
              ⚠
            </span>{' '}
            Przesiadka zerwana opóźnieniem: ten wariant jest niewykonalny
          </div>
        )}
        {leg.transfer_at_risk && (
          <div className="leg__warning">
            <span role="img" aria-label="Uwaga">
              ⚠
            </span>{' '}
            Przesiadka zagrożona opóźnieniem
          </div>
        )}
      </div>
    </li>
  )
}

interface Props {
  variant: Variant
  baseline?: Variant
  defaultOpen?: boolean
  /** Czy wariant jest teraz pokazany na mapie; `undefined` = strona bez mapy. */
  selected?: boolean
  onSelect?: () => void
}

export function VariantCard({ variant, baseline, defaultOpen = false, selected, onSelect }: Props) {
  const [open, setOpen] = useState(defaultOpen)
  const detailsId = useId()
  const rides = variant.legs.filter((leg) => leg.type === 'ride')
  const later =
    baseline && variant.labels.includes('leave_later') && baseline !== variant
      ? minutesBetween(baseline.leave_at, variant.leave_at)
      : null
  const firstRide = rides[0]
  const lastRide = rides[rides.length - 1]
  const maxDelayMin = rides.reduce((acc, leg) => {
    const mins = leg.delay_seconds ? Math.round(leg.delay_seconds / 60) : 0
    return Math.abs(mins) > Math.abs(acc) ? mins : acc
  }, 0)

  return (
    <article
      className={`variant${selected ? ' variant--selected' : ''}`}
      aria-current={selected ? 'true' : undefined}
    >
      <button
        type="button"
        className="variant__summary"
        aria-expanded={open}
        aria-controls={detailsId}
        onClick={() => {
          onSelect?.()
          setOpen((value) => !value)
        }}
      >
        <span className="variant__times">
          <span className="time time--big">{formatClock(variant.leave_at)}</span>
          <span aria-hidden="true" className="variant__arrow">
            →
          </span>
          <span className="sr-only"> przyjazd </span>
          <span className="time time--big">{formatClock(variant.arrive_at)}</span>
        </span>
        <span className="variant__right">
          <span className="variant__duration">{formatDuration(variant.duration_minutes)}</span>
          <svg
            className="variant__chevron"
            viewBox="0 0 16 16"
            width="16"
            height="16"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M4 6l4 4 4-4" />
          </svg>
        </span>
        <span className="variant__lines variant__lines--multimodal" aria-label="Linie">
          {variant.legs.map((leg, index) => {
            if (leg.type === 'walk') {
              if (leg.minutes <= 0) return null
              return (
                <span key={index} className="variant__line" aria-hidden="true">
                  {index > 0 && <span className="variant__sep">›</span>}
                  <span className="transit-step transit-step--walk">
                    <WalkStepIcon />
                    <span>{`${leg.minutes} min`}</span>
                  </span>
                </span>
              )
            }
            return (
              <span key={index} className="variant__line">
                {index > 0 && (
                  <span className="variant__sep" aria-hidden="true">
                    ›
                  </span>
                )}
                <LineBadge line={leg.line} kind={leg.kind} />
              </span>
            )
          })}
        </span>
        {variant.legs.length > 0 && (
          <span className="fusion-bar" aria-hidden="true">
            {variant.legs.map((leg, index) => {
              const kind = leg.type === 'walk' ? 'walk' : leg.kind
              return (
                <span
                  key={index}
                  className={`fusion-bar__seg fusion-bar__seg--${kind}`}
                  style={{ flexGrow: Math.max(2, legMinutes(leg)) }}
                />
              )
            })}
          </span>
        )}
        {firstRide && lastRide && (
          <span className="variant__endpoints">
            {firstRide.board.name} → {lastRide.alight.name}
          </span>
        )}
        <span className="variant__meta">
          {transfersText(variant.transfers)} · pieszo ok. {variant.walk_minutes} min
        </span>
        {(hasMissedTransfer(variant) || variant.labels.length > 0 || maxDelayMin !== 0) && (
          <span className="variant__labels">
            {hasMissedTransfer(variant) && (
              <span className="chip chip--delay">Przesiadka zerwana</span>
            )}
            {maxDelayMin !== 0 && (
              <span className="chip chip--delay">
                {maxDelayMin > 0 ? `+${maxDelayMin} min` : `${maxDelayMin} min`}
              </span>
            )}
            {variant.labels.map((label) => (
              <span key={label} className={`chip chip--${label}`}>
                {LABEL_TEXT[label]}
              </span>
            ))}
          </span>
        )}
      </button>
      {later !== null && later > 0 && (
        <p className="variant__note">
          Wyjście o {later} min później niż przy najbliższym odjeździe, a przyjazd nie później.
        </p>
      )}
      <div id={detailsId} className="variant__details" hidden={!open}>
        <ol className="timeline">
          {variant.legs.map((leg, index) => (
            <LegRow key={index} leg={leg} />
          ))}
        </ol>
        {variant.notes.length > 0 && (
          <ul className="variant__notes" aria-label="Twoje reguły w tym wariancie">
            {variant.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        )}
        {variant.explanation.length > 0 && (
          <ul className="variant__explanation" aria-label="Dlaczego ten wariant">
            {variant.explanation.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        )}
      </div>
    </article>
  )
}
