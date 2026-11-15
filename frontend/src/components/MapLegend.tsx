interface Props {
  vehicleCount: number
  className?: string
  showLiveCount?: boolean
}

/** Legenda oznaczeń mapowych oraz wskaźnik pojazdów na żywo. */
export function MapLegend({ vehicleCount, className = 'map-hud', showLiveCount = true }: Props) {
  return (
    <div className={className} aria-hidden="true">
      <span className="map-hud__item">
        <span className="map-hud__swatch map-hud__swatch--bus" />
        Autobus
      </span>
      <span className="map-hud__item">
        <span className="map-hud__swatch map-hud__swatch--tram" />
        Tramwaj
      </span>
      <span className="map-hud__item">
        <span className="map-hud__swatch map-hud__swatch--walk" />
        Pieszo
      </span>
      {showLiveCount && vehicleCount > 0 && (
        <span className="map-hud__live">● {vehicleCount} na żywo</span>
      )}
    </div>
  )
}
