export type Source = 'scheduled' | 'realtime' | 'estimated' | 'user_rule'

export interface Place {
  label: string
  lat: number
  lon: number
}

export interface SavedRoute {
  id: number
  name: string
  origin: Place
  via?: Place | null
  destination: Place
  created_at: string
  updated_at: string
}

export interface RouteInput {
  name: string
  origin: Place
  via?: Place | null
  destination: Place
}

export interface StopGroup {
  name: string
  lat: number
  lon: number
  stop_count: number
}

export interface StopRef {
  id: number
  name: string
  lat: number
  lon: number
}

export interface WalkLeg {
  type: 'walk'
  from_name: string | null
  to_name: string | null
  minutes: number
  seconds: number
  estimated: true
  path?: [number, number][] // droga do narysowania: po ulicach albo prosta
  method?: 'streets' | 'straight_line'
}

export interface RideLeg {
  type: 'ride'
  line: string
  route_id: string
  kind: 'bus' | 'tram'
  headsign: string
  board: StopRef
  alight: StopRef
  departs_at: string
  arrives_at: string
  source: Source
  arrival_source: Source
  delay_seconds: number | null
  transfer_at_risk: boolean
  transfer_missed: boolean
  rule_minutes: number
  path: PathStop[]
  shape?: [number, number][] // przebieg po ulicach; brak lub pusty = rysujemy po przystankach
  trip_id: string
  service_date: string
}

export interface PathStop {
  id: number
  name: string
  lat: number
  lon: number
  at: string
}

export type Leg = WalkLeg | RideLeg

export type VariantLabel =
  'baseline' | 'earliest_arrival' | 'fewest_transfers' | 'leave_later' | 'preferred'

export interface Variant {
  leave_at: string
  arrive_at: string
  duration_minutes: number
  transfers: number
  walk_minutes: number
  labels: VariantLabel[]
  notes: string[]
  explanation: string[]
  source: Source
  legs: Leg[]
}

export interface Journeys {
  depart_at: string
  window_minutes: number
  live: boolean
  live_note: string | null
  rules_applied: number
  rules_note: string | null
  origin_stops: number
  destination_stops: number
  walk_only_minutes: number | null
  variants: Variant[]
}

export interface SearchParams {
  from: Place
  to: Place
  departAt?: string
  window?: number
}

export type RuleKind = 'penalty' | 'avoid' | 'prefer'

export interface Rule {
  id: number
  route_id: number
  kind: RuleKind
  line: string
  minutes: number
  from_time: string | null
  to_time: string | null
  days: number[]
  note: string
}

export type RuleInput = Omit<Rule, 'id' | 'route_id'>

export interface Departure {
  line: string
  route_id: string
  kind: 'bus' | 'tram'
  headsign: string
  trip_id: string
  scheduled_at: string
  expected_at: string
  delay_seconds: number | null
  minutes_until: number
  source: 'scheduled' | 'realtime'
}

export interface NearbyStop {
  id: number
  name: string
  lat: number
  lon: number
  distance_m: number
  walk_seconds: number
  walk_minutes: number
  lines: string[]
  departures: Departure[]
  /** Czy dla przystanku są dane na żywo (brak pola: starsza wersja API). */
  live?: boolean
}

export interface StopDepartures {
  stop: StopRef
  at: string
  live: boolean
  live_note: string | null
  departures: Departure[]
}

export interface Vehicle {
  vehicle_id: number
  line: string
  headsign: string
  lat: number
  lon: number
  delay_seconds: number
  speed_kmh: number
  direction: number
  updated_at: string
  /** Rodzaj z rozkładu; brak albo `null`, gdy backend nie dopasował linii. */
  kind?: 'bus' | 'tram' | null
}

export interface PlaceHit {
  label: string
  subtitle: string
  lat: number
  lon: number
  kind: 'stop' | 'place' | 'address'
}

export interface PlacesResult {
  places: PlaceHit[]
  geocoder_available: boolean
}

export interface Bounds {
  south: number
  west: number
  north: number
  east: number
}

export interface AssistantStatus {
  enabled: boolean
  provider: 'gemini'
  demo_url: string | null
}

export interface AssistantRequest {
  audio_base64?: string
  mime_type?: 'audio/wav'
  text?: string
  here?: { lat: number; lon: number }
  previous?: { heard: string; question: string }
}

export interface AssistantProposal {
  label: string
  reason: string
  origin: PlaceHit
  via: PlaceHit | null
  destination: PlaceHit
  /** Za ile minut od teraz liczono `summary` (0 = wyjście od razu). */
  depart_in_minutes: number
  summary: {
    leave_at: string
    arrive_at: string
    duration_minutes: number
    transfers: number
    walk_minutes: number
    lines: string[]
    source: Source
  } | null
}

export interface AssistantReply {
  kind: 'proposals' | 'question' | 'none'
  heard: string
  message: string
  question: string | null
  options: string[]
  proposals: AssistantProposal[]
}
