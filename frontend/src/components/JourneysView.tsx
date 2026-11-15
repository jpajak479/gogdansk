import type { AsyncState } from '../hooks/useAsync'
import type { Journeys, Variant } from '../api/types'
import { formatClock, formatDay, formatDuration } from '../lib/time'
import { findBaseline, pickRecommended } from '../lib/variants'
import { EmptyState, ErrorMessage, Skeleton } from './StateViews'
import { VariantCard } from './VariantCard'

interface Props {
  state: AsyncState<Journeys>
  /** Wariant narysowany na mapie (jeśli strona ma mapę) i obsługa wyboru innego. */
  selected?: Variant | null
  onSelect?: (variant: Variant) => void
}

export function JourneysView({ state, selected, onSelect }: Props) {
  if (state.loading && !state.data) return <Skeleton />
  if (state.error) return <ErrorMessage error={state.error} onRetry={state.reload} />
  const journeys = state.data
  if (!journeys) return null

  const recommended = pickRecommended(journeys.variants)
  const baseline = findBaseline(journeys.variants)

  return (
    <div className="journeys" aria-live="polite" aria-busy={state.loading}>
      {recommended ? (
        <section className="banner" aria-label="Kiedy wyjść">
          <div className="banner__row">
            <p className="banner__title">
              Wyjdź o <strong>{formatClock(recommended.leave_at)}</strong>
            </p>
            <span className="banner__pill">{formatDay(recommended.leave_at)}</span>
          </div>
          <p className="banner__sub">
            Dojedziesz o <strong>{formatClock(recommended.arrive_at)}</strong> (
            {formatDuration(recommended.duration_minutes)}).
          </p>
        </section>
      ) : (
        <EmptyState title="Brak połączeń w tym oknie czasowym">
          <p>Spróbuj innej godziny. Aplikacja obejmuje tylko komunikację ZTM Gdańsk.</p>
          {journeys.walk_only_minutes !== null && (
            <p>Pieszo ok. {journeys.walk_only_minutes} min (szacunek).</p>
          )}
        </EmptyState>
      )}
      {journeys.variants.map((variant, index) => (
        <VariantCard
          key={`${variant.leave_at}-${variant.arrive_at}-${variant.transfers}-${index}`}
          variant={variant}
          baseline={baseline}
          defaultOpen={variant === recommended}
          selected={selected === undefined ? undefined : variant === selected}
          onSelect={onSelect ? () => onSelect(variant) : undefined}
        />
      ))}
      {recommended && journeys.walk_only_minutes !== null && (
        <p className="muted journeys__walk">
          Pieszo prosto do celu: ok. {journeys.walk_only_minutes} min (szacunek).
        </p>
      )}
      {journeys.rules_note && (
        <p className="notice" role="status">
          {journeys.rules_note}
        </p>
      )}
      {journeys.live_note && <p className="muted journeys__note">{journeys.live_note}</p>}
    </div>
  )
}
