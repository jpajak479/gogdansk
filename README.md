# GoGdańsk

Planer podróży komunikacją miejską ZTM Gdańsk (autobusy i tramwaje). Zamiast listy „najbliższych odjazdów” pokazuje
kilka wariantów przejazdu, także z przesiadkami, i podpowiada, **kiedy wyjść**: odjazd „za minutę” bywa gorszy od
późniejszego, więc aplikacja szuka w oknie czasowym i potrafi powiedzieć „wyjdź 12 minut później, dojedziesz o tej samej porze”.

- **Wersja online:** https://jpvibes.pl/gogdansk/ (tam działa też asystent głosowy AI)
- **Wideo z prezentacją (ok. 2 min, lektorka):** [pełna jakość 1080p](https://jpvibes.pl/gogdansk/film/gogdansk.mp4) (też przycisk „Film” w aplikacji) lub [kopia w repozytorium](docs/demo.mp4)
- Zadanie rekrutacyjne na staż (Xelerit). Autor: Jan Pająk.

> **Asystent głosowy AI nie zadziała po uruchomieniu lokalnym**, bo wymaga własnego klucza Google (Gemini), którego nie
> ma w repozytorium. Po kliknięciu nagrywania aplikacja wyświetli komunikat z zaproszeniem na wersję online; reszta
> działa normalnie. Własny klucz można ustawić w `backend/.env` ([jak](docs/API_I_OGRANICZENIA.md#konfiguracja-asystenta-głosowego-opcjonalnie)).

## Funkcje
- **Mapa i planer „skąd → dokąd”** (Leaflet): cel to nazwa miejsca, ulica albo kliknięcie w mapę; wybrany wariant jest
  narysowany po ulicach (pieszo, autobus, tramwaj), z pojazdami na żywo.
- **Warianty** (1–4, do 2 przesiadek) z etykietami „Najbliższy odjazd”, „Najwcześniej na miejscu”, „Najmniej przesiadek”
  i „Wyjdź później, dojedziesz tak samo”; baner „Kiedy wyjść”; punkt pośredni „Przez” (A → C → B).
- **Moje trasy** (główne CRUD): zapisane trasy z godziną wyjścia na liście i **Twoje reguły** („dolicz +10 min linii 122
  rano”, „unikaj linii N1”).
- **Dane na żywo** z API ZTM (opóźnienia przesuwają godziny; bez nich aplikacja pokazuje, że używa rozkładu) i **najbliższe przystanki**.
- **Źródło każdego czasu** (`scheduled` / `realtime` / `estimated` / `user_rule`): prognoza nigdy nie udaje pomiaru, a dojście pieszo jest zawsze szacunkiem.
- **Asystent głosowy AI** (Gemini): „jestem pod Galerią Bałtycką, chcę nad morze” → 1–4 propozycje tras. Godziny liczy
  planer, nie model; agent ma narzędzia tylko do odczytu ([ADR 0007](docs/adr/0007-asystent-glosowy.md)).
- Trzy style wyglądu (Szałwia, Grafit, Krem), jasny/ciemny motyw, obsługa klawiatury.

## Uruchomienie krok po kroku
**Wymagania:** Linux/macOS, `git`, `make`, Python ≥ 3.12, Node.js 22.22+ (albo 24.15+) z npm. Potrzebny internet (dane ZTM, pakiety).

```bash
git clone https://github.com/jpajak479/gogdansk.git gogdansk
cd gogdansk
```
**1. Instalacja zależności** (backend: `backend/.venv`, frontend: `npm ci`):
```bash
make setup
```
**2. Dane rozkładu ZTM** (pobiera ok. 26 MB, buduje bazę ok. 100 MB w `backend/data/`, kilka–kilkanaście sekund):
```bash
make data
```
**3. Uruchomienie API** (terminal nr 1; dokumentacja: http://localhost:8000/docs):
```bash
make dev-api
```
**4. Uruchomienie frontendu** (terminal nr 2):
```bash
make dev-web
```
**5. Otwórz** http://localhost:5173

Opcjonalnie (lepsze rysowanie tras): `make data-shapes` (kilka sekund, trasy pojazdów po ulicach) i `make data-walk`
(ok. 30 min, dojście pieszo po ulicach z OpenStreetMap); potem uruchom API ponownie. Bez nich wszystko działa, tylko z liniami prostymi.

Bez `make`:
```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m app.cli.build_timetable --download
.venv/bin/uvicorn app.main:app --reload --port 8000
# drugi terminal
cd frontend && npm ci && npm run dev
```
Rozkład ZTM jest publikowany na ok. dwa tygodnie; gdy wygaśnie, powtórz `make data`. Konfiguracja (opcjonalna):
`cp backend/.env.example backend/.env` (m.in. `LIVE_DATA=0`, `GEOCODER=0`, klucz asystenta).

## Opis techniczny
```mermaid
flowchart LR
    UI[React + TypeScript] -->|REST, X-Client-Id| API[FastAPI]
    API --> R[Moje trasy<br/>SQLModel + SQLite]
    API --> S[journey_search<br/>okno czasowe + pareto]
    S --> RAPTOR[RAPTOR<br/>czysta funkcja]
    RAPTOR --> TT[(rozkład GTFS<br/>SQLite, tylko odczyt)]
    API --> L[nakładka live] -->|opóźnienia| ZTM[API ZTM Gdańsk]
    GTFS[GTFS ZTM] -->|make data| TT
```
- **Architektura:** `backend/` FastAPI w warstwach `api → services → repositories` (`clients` = integracje), RAPTOR jako
  czysty moduł bez I/O; `frontend/` React 19 + TypeScript + Vite. Stack: SQLite, pytest, Vitest, ruff, mypy `--strict`, oxlint, GitHub Actions.
- **Algorytm:** podstawowy RAPTOR uruchamiany dla każdej minuty z odjazdami w oknie 45 min (okno rośnie do 4 h, gdy nic
  nie ma), zostają połączenia niezdominowane (wyjście ↑, przyjazd ↓, przesiadki ↓); wariant bazowy zawsze jest na liście.
  Dane live są nakładką na gotowe warianty, nie zmianą rozkładu ([ADR 0002](docs/adr/0002-raptor-i-jego-granice.md),
  [ADR 0003](docs/adr/0003-warianty-w-oknie-i-nakladka-live.md)).
- **API:** prefiks `/api/v1`, trasy użytkownika przypisane do przeglądarki nagłówkiem `X-Client-Id` (UUID; świadomie bez
  logowania), jednolity format błędów `{"error": {"code", "message"}}`. Lista endpointów, konfiguracja i **ograniczenia**
  (zasięg tylko ZTM Gdańsk, dojście pieszo to szacunek, brak danych o korkach): [docs/API_I_OGRANICZENIA.md](docs/API_I_OGRANICZENIA.md).
- **Struktura:** `backend/`, `frontend/`, `deploy/` (wdrożenie w jednym kontenerze), `docs/` (plan, dziennik pracy, ADR),
  `video-v2/` (generator wideo), `.claude/` i `.codex/` (konfiguracja agentów), `CLAUDE.md` / `AGENTS.md` (instrukcje dla agentów).

## Testy
```bash
make test      # testy backendu i frontendu
make check     # lint + typy + testy z pokryciem + build, jak w CI
```
Backend: 1071 testów, pokrycie 99,7% (próg 90%); frontend: 224 testy, ok. 98% linii. Testy nie wymagają sieci ani klucza
(asystent jest testowany z fałszywym modelem). Algorytm jest weryfikowany testem z oraklem (300 losowych rozkładów
porównywanych z wyszukiwaniem siłowym) i kontrolą mutacyjną.

## Jak pracowałem z AI
Pełny, prowadzony na bieżąco dziennik: [docs/DZIENNIK_PRACY.md](docs/DZIENNIK_PRACY.md).
- **Narzędzia:** Claude Code (kod, testy, ADR-y, dziennik), drugi niezależny agent do przeglądów i testów end-to-end,
  Gemini jako funkcja aplikacji (asystent głosowy), ElevenLabs (lektor wideo).
- **Podział pracy:** ja ustalałem produkt, zakres (P0/P1/P2) i wygląd oraz zatwierdzałem każdy krok; agent proponował
  rozwiązania i pisał kod z testami. Decyzje projektowe są w `docs/adr/`.
- **Weryfikacja:** nie ufałem deklaracjom agenta: algorytm porównuję z oraklem, dane sprawdzałem na prawdziwych plikach
  ZTM, a trzy przeglądy zewnętrzne (opisane w dzienniku) znalazły m.in.
  błędy przy zmianie czasu (DST), które naprawiłem z testami.
- **Granice AI:** asystent ma tylko narzędzia do odczytu, a jego odpowiedzi to propozycje do wyboru, nie pomiar.

## Dane i licencje
Rozkład i dane na żywo: otwarte dane ZTM Gdańsk (`ckan.multimediagdansk.pl`, warunki: regulamin zbioru). Ulice i miejsca:
© współtwórcy OpenStreetMap (ODbL). Kod: MIT (`LICENSE`). Skill `modern-web-guidance`: Apache-2.0 (Google Chrome).
