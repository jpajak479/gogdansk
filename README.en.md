[Polski](README.md) · **English**

# GoGdańsk

A journey planner for public transport in Gdańsk, Poland (ZTM buses and trams). Instead of a list of "next departures"
it shows several ways to get there, transfers included, and tells you **when to leave**: the vehicle leaving "in one
minute" can be worse than a later one, so the app can say "leave 12 minutes later and arrive at the same time".

**[Live version](https://jpajak479.pl/gogdansk/)** · [Video presentation, in Polish (about 2 min)](https://jpajak479.pl/gogdansk/film/gogdansk.mp4)

The user interface is in Polish.

![GoGdańsk map and planner](docs/screenshot.jpg)

## Features
- **Map and from → to planner:** pick a place name, a street or a point on the map; the chosen option is drawn along
  the streets (walking, bus, tram), with live vehicle positions.
- **Journey options** (1–4, up to 2 transfers) labelled as next departure, earliest arrival, fewest transfers or
  "leave later, arrive the same"; optional via point.
- **My routes:** saved routes with the time to leave, plus **personal rules** ("add 10 minutes to line 122 in the
  morning", "avoid line N1").
- **Live data** from the ZTM API shifts times by current delays; without it the app says it is using the timetable.
- **A source for every time** (timetable, measurement, estimate, user rule): a forecast is never shown as a measurement.
- Nearby stops, three visual styles, keyboard support.

## Tech stack
**Backend:** Python, FastAPI, SQLModel, SQLite · **Frontend:** React 19, TypeScript, Vite, Leaflet ·
**Quality:** pytest, Vitest, ruff, mypy `--strict`, oxlint, GitHub Actions · **Deployment:** Docker, nginx

```mermaid
flowchart LR
    UI[React + TypeScript] -->|REST| API[FastAPI]
    API --> R[(My routes<br/>SQLite)]
    API --> S[time window search]
    S --> RAPTOR[RAPTOR]
    RAPTOR --> TT[(GTFS timetable<br/>SQLite)]
    API --> L[live overlay] --> ZTM[ZTM Gdańsk API]
```

- **Algorithm:** my own implementation of basic RAPTOR, run for every minute with departures in a 45-minute window
  (widened up to 4 hours if nothing is found). Only options not dominated on departure time, arrival time and number
  of transfers are kept ([ADR 0002](docs/adr/0002-raptor-i-jego-granice.md), [ADR 0003](docs/adr/0003-warianty-w-oknie-i-nakladka-live.md)).
- **Architecture:** `api → services → repositories` layers, external integrations in `clients`, RAPTOR free of I/O.
- **API and limitations:** [docs/API_I_OGRANICZENIA.md](docs/API_I_OGRANICZENIA.md) (in Polish, like the other documents).

## Running locally
Requirements: Linux or macOS, `git`, `make`, Python 3.12+, Node.js 22.22+ (or 24.15+), internet access.

```bash
git clone https://github.com/jpajak479/gogdansk.git
cd gogdansk
make setup      # dependencies
make data       # downloads the ZTM timetable and builds the database
make dev-api    # terminal 1: http://localhost:8000/docs
make dev-web    # terminal 2: http://localhost:5173
```

Optional: `make data-shapes` (vehicle routes along streets) and `make data-walk` (walking along streets, about 30 min).
ZTM publishes the timetable about two weeks ahead; run `make data` again once it expires.

## Tests
```bash
make test     # backend and frontend
make check    # lint, types, tests with coverage and build, as in CI
```
Backend: 1071 tests, 99.7% coverage (90% required). Frontend: 224 tests, about 98% of lines. The algorithm is checked
against brute-force search on 300 random timetables.

## Working with AI
Code and tests were written with an AI agent (Claude Code). I defined the product, scope and design and approved the
steps. I verified results with oracle tests (brute-force search), on real ZTM files and with independent reviews.
Details (in Polish): [work log](docs/DZIENNIK_PRACY.md), decisions: [`docs/adr/`](docs/adr/).

## Author and licences
Author: **Jan Pająk**. Code: [MIT](LICENSE). Timetable and live data: ZTM Gdańsk open data. Map, streets and places:
© OpenStreetMap contributors (ODbL). `modern-web-guidance` skill: Apache-2.0 (Google Chrome).
