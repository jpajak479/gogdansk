interface Props {
  line: string
  kind: 'bus' | 'tram'
}

/** Numer linii; kształt odznaki (prostokąt albo kapsuła) odróżnia autobus od tramwaju, nie tylko kolor. */
export function LineBadge({ line, kind }: Props) {
  const name = kind === 'tram' ? 'Tramwaj' : 'Autobus'
  return (
    <span className={`line line--${kind}`} aria-label={`${name} ${line}`} title={`${name} ${line}`}>
      {line}
    </span>
  )
}
