const TIME_ZONE = 'Europe/Warsaw'

const clock = new Intl.DateTimeFormat('pl-PL', {
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
  timeZone: TIME_ZONE,
})

const dayLabel = new Intl.DateTimeFormat('pl-PL', {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  timeZone: TIME_ZONE,
})

/** Godzina w strefie Warszawy, np. „07:42”. */
export function formatClock(iso: string): string {
  return clock.format(new Date(iso))
}

export function formatDay(iso: string): string {
  return dayLabel.format(new Date(iso))
}

/** „39 min” albo „1 h 05 min”. */
export function formatDuration(minutes: number): string {
  if (minutes < 60) return `${minutes} min`
  const hours = Math.floor(minutes / 60)
  const rest = String(minutes % 60).padStart(2, '0')
  return `${hours} h ${rest} min`
}

export function minutesBetween(fromIso: string, toIso: string): number {
  return Math.round((new Date(toIso).getTime() - new Date(fromIso).getTime()) / 60_000)
}

/** Wartość dla <input type="datetime-local"> w czasie Warszawy (RRRR-MM-DDTGG:MM). */
export function toLocalInputValue(date: Date): string {
  const parts = new Intl.DateTimeFormat('sv-SE', {
    timeZone: TIME_ZONE,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(date)
  return parts.replace(' ', 'T')
}
