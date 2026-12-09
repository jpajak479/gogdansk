# GoGdańsk — instrukcje dla agenta

Planer podróży komunikacją miejską ZTM Gdańsk: wybierasz skąd–dokąd, aplikacja pokazuje kilka wariantów
(także z przesiadkami), podpowiada, kiedy wyjść, i pozwala zapisać „Moje trasy”. Projekt jest osobistym
projektem portfolio (MVP), więc liczy się jakość, czytelność i uczciwy opis ograniczeń, nie liczba funkcji.

Decyzje: `docs/adr/`. Dziennik użycia AI: `docs/DZIENNIK_PRACY.md`. Opis dla użytkowników: `README.md` (polski) i `README.en.md` (angielski), zmieniać oba.

## Struktura
- `backend/` — FastAPI, SQLite, Python ≥ 3.12. Warstwy: `app/api` (routery) → `app/services` (logika) →
  `app/repositories` (dostęp do danych użytkownika). `app/clients` to integracje zewnętrzne (API ZTM).
  Algorytm wyszukiwania (RAPTOR) to czysty moduł bez I/O.
- `frontend/` — React 19, TypeScript, Vite, Vitest, oxlint, Prettier.
- `docs/` — plan, ADR (`docs/adr/`), dziennik pracy.

## Komendy (jedyny punkt wejścia: Makefile)
`make setup` · `make dev-api` · `make dev-web` · `make test` · `make coverage` · `make lint` ·
`make typecheck` · `make format` · **`make check`** (to samo co CI).

## Definicja „zrobione”
1. `make check` przechodzi (ruff, mypy --strict, oxlint, tsc, testy, build).
2. Nowa logika ma testy zachowania (asercje na wyniku, nie samo wykonanie linii). Backend: pokrycie ≥ 90%
   (bramka w `backend/pyproject.toml`). Frontend: cel ≥ 80%, bez bramki.
3. Zmiana API ma test endpointu i opis w README.
4. Wpis w `docs/DZIENNIK_PRACY.md` (komenda `/log-step`): co, decyzja i powód, co sprawdzono ręcznie.

## Konwencje
- Python: typy wszędzie (mypy strict), Pydantic dla wejścia/wyjścia, funkcje czyste tam, gdzie się da.
- Błędy API: jednolity format `{"error": {"code", "message"}}`; kody 400/404/409/422/503 (429 `rate_limited` tylko dla `/assistant`, bo każde zapytanie kosztuje; reszta API bez limitu),
  a nieobsłużony wyjątek to 500 `internal_error` (`UnexpectedErrorMiddleware` w `app/errors.py`, szczegóły tylko w logu);
  `X-Client-Id` jako UUID, a zapytania o trasy zawsze z warunkiem `client_id`.
- Każdy czas w odpowiedzi ma `source`: `scheduled` | `realtime` | `estimated` | `user_rule`.
  Prognoza (`estimated`) nigdy nie jest przedstawiana jako pomiar; dojście pieszo to zawsze „szacowane”.
- Dane live (API ZTM) są dodatkiem: brak lub awaria → tryb „tylko rozkład”, jasno oznaczony w odpowiedzi.
- API ZTM zwraca czasy w UTC (litera „Z”), GTFS ma czas lokalny Europe/Warsaw — zawsze przeliczać.
- Algorytm opisujemy dokładnie tak, jak jest zrobiony: podstawowy RAPTOR w oknie czasowym, nic więcej.
- Frontend: przed pracą nad HTML/CSS/JS użyj skilla `modern-web-guidance` (search → retrieve).
- Dane na żywo (`LIVE_DATA`) są dodatkiem: nakładka na gotowe warianty (ADR 0003), nigdy zmiana posortowanych kolumn rozkładu.
- Komentarze tylko tam, gdzie powód nie jest oczywisty. Nie dodawać funkcji ponad zakres P0/P1/P2.

## Czego nie robić
- Nie commitować danych GTFS, baz, `.env`, kluczy ani plików `*.zip` (są w `.gitignore`).
- Nie wykonywać `git commit`/`git push` bez wyraźnego polecenia użytkownika.
- Nie zgadywać formatu danych ZTM: sprawdzić na prawdziwym pliku/odpowiedzi i dopisać test.

## Zakres (kolejność)
P0: wybór przystanków → warianty (0–1 przesiadka) → porównanie → CRUD „Moje trasy”.
P1: źródła czasu, dane live, reguły użytkownika, wyjaśnienia szablonem, najbliższe przystanki.
P2: mapa, druga przesiadka w UI, model AI.

## Stan prac
- **Backend i dane:** kompletny: import GTFS (`make data`), RAPTOR w oknie czasowym z pareto i wariantem bazowym, CRUD „Moje trasy”, reguły użytkownika, `/places/*`, `/stops/*`, `/vehicles`, nakładka live z pamięcią awarii, punkt pośredni „Przez” (ADR 0006), dojście po ulicach (`make data-walk`, ADR 0008) i trasy pojazdów po ulicach (`make data-shapes`, ADR 0009), asystent głosowy AI (ADR 0007; bez klucza Google `503 assistant_disabled`).
- **Frontend:** mapa na pełnym ekranie (Leaflet) z panelem „Mapa” ↔ „Moje trasy”, trzy style (`szalwia` domyślny, `v8` „Grafit”, `krem`; `frontend/src/lib/designVariants.ts`, `frontend/src/styles/`), asystent głosowy (`VoiceAssistant.tsx`; bez klucza mówi, że jest wyłączony; link do dema tylko gdy ustawiono `ASSISTANT_DEMO_URL`), przycisk z filmem (`BrandBar.tsx`, okno `<dialog>` z odtwarzaczem).
- **Jakość:** `make check` zielony: backend 1071 testów (pokrycie 99,7%, próg 90%), frontend 224. Jeden test `pages.test.tsx › RoutesPage` bywa niestabilny w pełnym przebiegu.
- **Wideo demo:** generator w `video-v2/` (three.js, render klatka po klatce, ffmpeg; lektor ElevenLabs), opis w `video-v2/README.md`. Gotowy film: `docs/demo.mp4`.
- **Wersja online:** [działająca wersja](https://jpajak479.pl/gogdansk/) (wdrożenie w jednym kontenerze, opis: `deploy/gogdansk/README.md`). Rozkład GTFS jest ważny ok. dwóch tygodni; na VPS odświeża go `gogdansk-refresh.timer`, lokalnie `make data data-shapes data-walk`. Asystent AI na VPS wyłączony od 2026-12-08.
