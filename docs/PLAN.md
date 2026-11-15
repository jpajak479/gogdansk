# Plan projektu (roboczo: „Trasa Gdańsk”)

Stan (2026-11-13, noc): backend kompletny (GTFS, RAPTOR, warianty, API, reguły użytkownika, najbliższe przystanki, pojazdy, dane live, wyjaśnienia); frontend: mapa jako pierwszy widok (start z lokalizacji, cel jako miejsce lub ulica), „Przystanki w pobliżu”, reguły przy trasie; ostateczny wygląd od agenta graficznego; nagranie MP4 tuż przed publikacją (git na końcu). Dokument jest aktualizowany po każdym przeglądzie; sekcja 9 jest nadrzędna. Termin oddania: niedziela 2026-11-15, 23:59 (link do publicznego repozytorium GitHub i imię i nazwisko, zgodnie z mailem z zadaniem).

## 1. Opis projektu

### Cel
Planer podróży komunikacją miejską ZTM Gdańsk, który nie ogranicza się do „najbliższego odjazdu”. Mieszkańcy Gdańska wiedzą, że autobus odjeżdżający za minutę bywa wolniejszy od późniejszego (korki) albo że lepsza jest zupełnie inna linia. Aplikacja ma tę wiedzę wspierać danymi i zapisywać jako reguły użytkownika.

### Dla kogo
Osoba dojeżdżająca regularnie tą samą trasą (dom–praca/uczelnia), która chce w kilka sekund zobaczyć 2–4 sensowne warianty przejazdu i wiedzieć, kiedy wyjść.

### Funkcje (MVP)
1. **Moje trasy** (główne CRUD): zapisana trasa skąd–dokąd z nazwą (np. „Dom → Politechnika”), edycja, usuwanie, kolejność.
2. **Warianty przejazdu**: po wybraniu trasy 2–4 opcje, każda z: godziną wyjścia z domu, dojściem pieszo, liniami, przesiadkami, godziną przyjazdu, czasem całkowitym, opóźnieniem live i etykietą („najszybszy”, „najmniej przesiadek”, „wyjdź później, dojedziesz tak samo”).
3. **Przesiadki** (do 2 przesiadek, czyli 3 pojazdy).
4. **Najbliższe przystanki** od lokalizacji użytkownika: odległość, czas dojścia, linie, najbliższe odjazdy live.
5. **Korki i wiedza lokalna** (twist, patrz sekcja 4): opóźnienia live propagowane na resztę kursu oraz własne reguły użytkownika przy trasie (kara czasowa dla linii w danych godzinach, unikanie linii).
6. **Mapa**: przystanki, przebieg wariantu, pozycje pojazdów na wariancie.
7. **Widok „Kiedy wyjść”**: jedno duże zdanie: „Wyjdź o 7:42, dojedziesz o 8:21”.

### Czego świadomie NIE robimy
- Brak SKM, Gdyni, Sopotu (dane ZTM Gdańsk). Opisane w README.
- Brak danych o ruchu samochodowym. Korki widzimy pośrednio (opóźnienia pojazdów) i przez reguły użytkownika.
- Brak kont i logowania (trasy zapisane per urządzenie przez identyfikator klienta, patrz sekcja 3).
- Brak biletów, płatności, powiadomień push.

### Zakres AI (opcjonalny, dopiero na końcu)
Jedna funkcja: krótkie zdanie uzasadniające wariant („bo 122 ma dziś +9 min opóźnienia, a 199 jedzie po wolniejszym torze”) generowane przez Claude API na podstawie liczb z wyniku, z szablonowym fallbackiem bez klucza. Projekt musi działać bez klucza API. Decyzja po ukończeniu rdzenia.

## 2. Stos i architektura

| Warstwa | Wybór | Powód |
|---|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2 | czytelny kod, automatyczna dokumentacja OpenAPI, oferta stażu na Python |
| Baza | SQLite (plik); dane użytkownika przez SQLModel, rozkład (tylko do odczytu) przez czysty `sqlite3` | wymóg zadania (SQLite lub in-memory), zero konfiguracji |
| Rozkład | zbudowany z GTFS do pliku SQLite + wczytany do struktur w pamięci | RAPTOR potrzebuje szybkiego dostępu |
| Frontend | React + Vite + TypeScript, Leaflet + OpenStreetMap | popularny stos, osobny folder |
| Testy | pytest (backend), Vitest (frontend, kilka kluczowych) | jakość kodu |
| Dane | GTFS ZTM Gdańsk (statyczny) + API live `ckan2.multimediagdansk.pl` | oficjalne otwarte dane |

### Struktura repozytorium
```
/
├── README.md                 # opis, uruchomienie krok po kroku, AI, wideo
├── CLAUDE.md                 # instrukcje dla agenta (commitujemy)
├── docs/
│   ├── PLAN.md
│   ├── DZIENNIK_PRACY.md     # źródło sekcji „Jak używałem AI”
│   └── demo.gif              # nagranie działania
├── backend/
│   ├── app/
│   │   ├── main.py           # FastAPI, CORS, routery
│   │   ├── config.py
│   │   ├── api/              # routers: routes, journeys, stops, departures
│   │   ├── schemas/          # modele Pydantic (wejście/wyjście)
│   │   ├── services/         # raptor.py, journey_service.py, delay_service.py, geo.py
│   │   ├── repositories/     # dostęp do SQLite
│   │   ├── models/           # tabele
│   │   └── clients/          # klient API live ZTM (z cache)
│   ├── scripts/build_timetable.py   # pobiera GTFS, buduje bazę rozkładu
│   ├── tests/
│   └── pyproject.toml
└── frontend/
    ├── src/ (api/, components/, pages/, hooks/, lib/, styles/)
    └── package.json
```
Zasada warstw: router → service → repository. Router nie zawiera logiki, service nie zna HTTP, algorytm (`raptor.py`) jest czystą funkcją bez I/O.

## 3. Model danych i API

### Tabele użytkownika (SQLite)
- `saved_route`: id, client_id, name, origin_label, origin_lat, origin_lon, dest_label, dest_lat, dest_lon, created_at, position.
- `route_rule`: id, saved_route_id, kind (`penalty` | `avoid` | `prefer`), line (np. „122”), from_time, to_time, days (maska), minutes (dla kary), note.
- (opcjonalnie) `trip_log`: zapisane faktyczne czasy przejazdów.

`client_id`: losowy UUID generowany przez frontend i trzymany w localStorage, wysyłany w nagłówku `X-Client-Id`. Brak logowania, ale trasy są rozdzielone. Opisane w README jako świadome uproszczenie.

### Tabele rozkładu (zbudowane z GTFS, tylko do odczytu)
`stop`, `route`, `trip`, `stop_time`, `service_date`, kolumna `stops.base_name` (grupowanie słupków po nazwie bez numeru), `footpaths` (pary przystanków ≤ 300 m).

### Endpointy REST (prefiks `/api/v1`)
- `GET /routes`, `POST /routes`, `GET /routes/{id}`, `PUT /routes/{id}`, `DELETE /routes/{id}` (Moje trasy).
- `GET /routes/{id}/rules`, `POST /routes/{id}/rules`, `PUT /routes/{id}/rules/{rid}`, `DELETE /routes/{id}/rules/{rid}`.
- `GET /routes/{id}/journeys?depart_at=…&window=45` → warianty dla zapisanej trasy.
- `GET /journeys?from_lat&from_lon&to_lat&to_lon&depart_at&window` → wyszukiwanie ad hoc.
- `GET /stops/nearby?lat&lon&radius` → najbliższe przystanki.
- `GET /stops/{id}/departures` → odjazdy live z opóźnieniem.
- `GET /stops/search?q=` → wyszukiwarka przystanków.
- `GET /places/search?q=` → opcjonalnie adresy (patrz ryzyka).
- `GET /health`, `GET /meta` (zakres dat rozkładu, wersja danych).
Błędy: jednolity format `{ "error": {"code", "message"} }`, kody 400/404/422/429. CORS: jawna lista originów z konfiguracji.

## 4. Algorytm wyszukiwania

1. **Wejście**: punkt startu, punkt celu, czas, okno (np. 45 min), reguły trasy.
2. **Przystanki startowe/docelowe**: wszystkie w promieniu ~600 m, z czasem dojścia (haversine ÷ 4,5 km/h × współczynnik 1,25 na krzywizny ulic).
3. **Podstawowy RAPTOR uruchamiany dla kilku godzin odjazdu w oknie czasowym** (nie wersja profilowa/zakresowa, bez wielokryterialności poza czasem przyjazdu i liczbą przesiadek): rundy = liczba przejazdów (1, 2, 3). Piesze przesiadki ≤ 300 m, bufor 2 min. Poprawność sprawdza test z oraklem siłowym na małym rozkładzie.
4. **Pareto**: zostawiamy połączenia, których nie dominuje inne (wcześniejszy odjazd + wcześniejszy przyjazd + mniej przesiadek). To daje efekt „wyjdź później, dojedziesz tak samo”.
5. **Różnorodność**: patrz sekcja 9 (reguła po przeglądzie): nie scalamy wariantów po samym zestawie linii przed filtrem pareto; celujemy w 2–4 opcje.
6. **Korki (live)**: z `departures`/`gpsPositions` bierzemy opóźnienie pojazdu na kursie i dodajemy je do godzin dalszych przystanków (z malejącą wagą, żeby nie zakładać, że opóźnienie rośnie bez końca).
7. **Reguły użytkownika**: `penalty` dodaje minuty do czasu jazdy odcinka linii w zadanych godzinach, `avoid` odrzuca wariant, `prefer` obniża koszt. Wynik zawsze mówi, które reguły zadziałały.
8. **Ranking**: koszt = czas całkowity + 4 min × przesiadki + kary reguł. Etykiety wariantów liczone z porównania.

## 5. Plan krok po kroku (harmonogram)

Każdy krok kończy się: działającym kodem, testami, wpisem w `docs/DZIENNIK_PRACY.md`. Bez commitów w trakcie pracy: repozytorium git zakładamy na końcu jako jeden gotowy stan.

### Piątek 13.11 (wieczór)
- **Krok 0 — fundament repo** (≈45 min): struktura katalogów, `pyproject.toml`, `package.json`, `.gitignore` (bez GTFS i bazy), `CLAUDE.md` projektu, `README` szkielet. Kryterium: `pytest` uruchamia pusty test, `uvicorn` startuje, `/health` zwraca 200.
- **Krok 1 — dane** (≈1,5 h): `build_timetable.py` pobiera GTFS (URL z CKAN, nie z repo), czyta `stop_times` strumieniowo, filtruje do aktywnych dni, buduje SQLite. Obsługa godzin >24:00, grupowanie słupków, `footpath`. Kryterium: statystyki zgadzają się (1624 przystanki, 93 linie), test na próbce.
- **Krok 2 — RAPTOR** (≈2,5 h): czysta implementacja, testy na sztucznym rozkładzie (bezpośrednie, 1 przesiadka, 2 przesiadki, przesiadka niewykonalna, kurs po północy), potem test „na prawdziwych danych”: Wrzeszcz PKP → Muzeum II Wojny, porównanie z oficjalnym planerem ZTM ręcznie.

### Sobota 14.11
- **Krok 3 — okno czasowe i Pareto** (≈1,5 h): warianty, filtr pareto, etykiety (reguły w sekcji 9).
- **Krok 4 — API Moje trasy + reguły** (≈2 h): CRUD, walidacja, SQLite, testy API (`TestClient`), CORS.
- **Krok 5 — live** (≈2 h): klient ZTM z cache i limitem czasu, propagacja opóźnień, tryb awaryjny gdy ZTM nie odpowiada (rozkład bez live + znacznik w odpowiedzi).
- **Krok 6 — frontend: szkielet + Moje trasy + warianty** (≈4 h): strony wg projektu graficznego, klient API z typami, obsługa stanów (ładowanie, pusto, błąd).

### Niedziela 15.11
- **Krok 7 — mapa, najbliższe przystanki, reguły w UI** (≈3 h).
- **Krok 8 — dopracowanie UX**, dostępność (klawiatura, kontrast), tryb ciemny, wydajność (≈1,5 h). Przy pracy nad HTML/CSS/JS używamy skilla `modern-web-guidance` (search → retrieve).
- **Krok 9 — dokumenty** (≈1,5 h): README (opis, technologia, uruchomienie API i frontu, sekcja AI z dziennika), nagranie `docs/demo.gif`, zrzuty ekranu.
- **Krok 10 — oddanie** (do godz. 20:00, bufor 4 h): publiczne repo na GitHubie (zakłada Janek), push, sprawdzenie świeżego klona (`git clone` do pustego katalogu i uruchomienie wg README) i zielonego CI, wysyłka zgłoszenia zgodnie z mailem z zadaniem.
- **Opcjonalnie** (tylko jeśli zostanie czas): zdanie uzasadnienia przez Claude API.

### Drabina zakresu (jeśli czas się kurczy)
Bezpośrednie → +1 przesiadka → +2 przesiadki → okno czasowe → live → reguły użytkownika → mapa → AI. Każdy szczebel jest samodzielnie oddawalny.

## 6. Ryzyka i odpowiedzi
| Ryzyko | Odpowiedź |
|---|---|
| GTFS ważny tylko do 27.11 | skrypt buduje dane przy instalacji; README opisuje odświeżenie; `/meta` pokazuje zakres dat |
| Wyszukiwanie adresów (geokodowanie) | MVP: wybór przystanku z wyszukiwarki, punkt na mapie, „moja lokalizacja”; adresy (Nominatim) tylko jeśli zostanie czas, z limitem zapytań |
| Pamięć/czas startu przy 131 MB `stop_times` | budowa jednorazowa do SQLite, w pamięci tylko aktywne dni (15), indeksy po przystanku |
| API live ZTM niedostępne podczas oceny | tryb awaryjny rozkładowy, jasne oznaczenie w UI |
| Rekruter nie ma Node/Pythona | README podaje wymagane wersje i jedną komendę na każdą część; opcjonalnie `docker-compose` jeśli zostanie czas |
| Licencja danych | przed publikacją sprawdzić regulamin ZTM (`regulamin-korzystania-z-danych.pdf` na CKAN), dodać atrybucję w README i stopce aplikacji |
| Bezpieczeństwo | walidacja wejścia, limity zapytań, brak sekretów w repo, `.env.example` |

## 7. Wymagania z maila a nasze pokrycie
- Osobne foldery FE/BE ✔ · REST + CRUD ✔ (`/routes`, `/rules`) · CORS ✔ · SQLite ✔ · UX/UI ✔ (projekt graficzny) · Creative twist ✔ (korki + wiedza lokalna) · AI opcjonalne · README z instrukcją i opisem AI ✔ (z dziennika) · nagranie ✔ · pliki agenta w repo ✔ (`CLAUDE.md`, `docs/DZIENNIK_PRACY.md`).

## 8. Inżynieria agentowa, jakość i prezentacja repo (dodane 2026-11-13)

Cel dodatkowy: repo ma pokazać, że potrafimy pracować z agentami AI w sposób kontrolowany i powtarzalny, a kod jest przetestowany (≥ 90%), czysty i dobrze opisany.

### 8.1 Środowisko dla agentów (commitowane)
```
CLAUDE.md                      # instrukcje dla Claude Code: cel, komendy, konwencje, czego nie robić
AGENTS.md                      # to samo w formacie neutralnym; krótki, wskazuje na CLAUDE.md
.claude/
├── settings.json              # uprawnienia (allowlista komend), 1 hook (formatowanie)
├── agents/                    # tylko 2: test-writer, code-reviewer
├── commands/                  # tylko 2: /check, /log-step
└── skills/modern-web-guidance # wytyczne frontendowe Google (licencja Apache-2.0 dołączona)
docs/adr/                      # krótkie ADR 0001–0005 (baza rozkładu, RAPTOR, warianty i live, reguły, miejsca i mapa)
docs/DZIENNIK_PRACY.md         # dziennik użycia AI
```
Zasady:
- **Instrukcje w repo są napisane dla repo**, nie dla mnie osobiście: bez ścieżek z katalogu domowego, bez wzmianek o VPS, adresów e-mail ani innych projektów. Prywatny notatnik roboczy jest w `CLAUDE.local.md` (w `.gitignore`, nie trafia do repo), a `CLAUDE.md` jest napisany dla repo (cel, stack, komendy, konwencje, testy, definicja „zrobione”).
- `CLAUDE.md` zawiera: komendy (`make test`, `make lint`, `make coverage`, `make dev`), architekturę warstw i zasadę „router → service → repository”, konwencje nazw, wymóg testów przed zakończeniem zadania, zakaz commitowania danych GTFS/sekretów, definicję „zrobione” (testy zielone, pokrycie ≥ próg, lint i typy czyste, wpis w dzienniku).
- `.claude/settings.json`: allowlista tylko konkretnych komend (`make *`, `pytest`, `ruff`, `npm run *`, `npx -y modern-web-guidance@latest *`), nigdy gołe `npx *`/`curl *`; hooki po edycji uruchamiają formatowanie i szybkie testy zmienionego modułu.
- Subagenci mają wąskie uprawnienia i jedno zadanie (np. `test-writer` pisze testy dla wskazanego modułu i nie zmienia kodu produkcyjnego; `code-reviewer` tylko czyta).
- Nic z sekretów w repo: `.env.example`, `.gitignore` obejmuje `.env`, `*.sqlite`, `data/`, `*.zip`.

### 8.2 Testy i pokrycie ≥ 90%
- **Backend (pytest + pytest-cov, `--cov-branch`, `--cov-fail-under=90`)**: testy jednostkowe czystych funkcji (RAPTOR, geo, reguły, scoring, propagacja opóźnień), testy integracyjne API przez `TestClient` na małej bazie testowej (fixture z mini-GTFS), testy klienta ZTM na zamockowanych odpowiedziach (bez sieci w CI), testy kontraktu (schemat OpenAPI). Dane testowe: kilkanaście sztucznych przystanków i kursów, w tym przesiadka niewykonalna i kurs po północy.
- **Frontend (Vitest + Testing Library, cel ≥ 80%, raport bez bramki w CI, decyzja po przeglądzie uwag)**: komponenty (wiersz wariantu, formularz reguły, odznaka linii), hooki, klient API z mockiem (MSW), kluczowe przepływy. Opcjonalnie 1–2 testy e2e Playwright (dodaj trasę → zobacz warianty), jeśli starczy czasu.
- Uczciwość pokrycia: próg liczy kod produkcyjny; wyłączamy tylko pliki generowane i konfigurację, każdy wyjątek zapisany w `pyproject.toml` z powodem. Pokrycie nie jest celem samym w sobie: testy sprawdzają zachowanie (asercje), nie tylko wykonanie linii.
- Podejście: testy powstają razem z kodem w każdym kroku (test najpierw dla algorytmu). Raport pokrycia (`coverage.xml` + podsumowanie w README) generuje CI.

### 8.3 Jakość kodu i automatyzacja
- Python: `ruff` (lint + format), `mypy --strict` dla `app/`, typy wszędzie. TypeScript: `strict`, oxlint, Prettier.
- `Makefile` jako jedyny punkt wejścia: `make setup`, `make data`, `make dev`, `make test`, `make coverage`, `make lint`, `make check` (wszystko jak w CI).
- `pre-commit` (ruff, prettier, sprawdzenie dużych plików i sekretów).
- **GitHub Actions** (`.github/workflows/ci.yml`): backend (lint, typy, testy z progiem 90%), frontend (lint, typy, testy, build), cache zależności, raport pokrycia jako artefakt. Znaczki statusu w README.
- `.editorconfig`, `LICENSE` (MIT dla naszego kodu, osobno atrybucja danych ZTM i licencja skilla Apache-2.0), (bez `CONTRIBUTING.md` i szablonu PR: niepotrzebne w jednoosobowym MVP).
- Bez docker-compose i devcontainera (zrezygnowano po przeglądzie uwag: nie wnoszą wartości do tego MVP).

### 8.4 README (struktura)
1. Nazwa, jedno zdanie i znaczki (CI, pokrycie, licencja) oraz GIF demonstracyjny na górze.
2. Dlaczego (problem korków i „późniejszy bywa szybszy”), funkcje.
3. Architektura z diagramem (Mermaid): warstwy, przepływ danych, RAPTOR.
4. Stack i ciekawsze rozwiązania (RAPTOR w oknie czasowym, pareto, propagacja opóźnień, reguły użytkownika, tryb awaryjny).
5. Uruchomienie krok po kroku: wymagania (wersje Pythona i Node), `make setup`, `make data`, `make dev` (API na :8000, front na :5173), osobno komendy ręczne dla API i frontu.
6. API (tabela endpointów, link do `/docs`).
7. Testy i jakość (jak uruchomić, aktualne pokrycie, co jest mockowane).
8. **Jak pracowałem z AI** (z dziennika): narzędzia, subagenci, komendy, zasady z `CLAUDE.md`, co weryfikowałem ręcznie, czego AI nie robiło (np. zatwierdzanie planu, publikacja).
9. Ograniczenia i dalszy rozwój (SKM/Gdynia, ruch drogowy, konta, powiadomienia).
10. Źródła danych i atrybucja (ZTM Gdańsk, OpenStreetMap), licencje.

### 8.5 Opis repozytorium na GitHubie
- **Description (≤ 350 znaków)**: „Planer podróży komunikacją miejską ZTM Gdańsk z przesiadkami (RAPTOR), korkami z danych live i własnymi regułami użytkownika. FastAPI + React/TypeScript, testy ≥ 90%, CI, środowisko dla agentów AI (Claude Code, Cursor, Copilot).”
- **Topics**: `gdansk`, `public-transport`, `gtfs`, `raptor`, `fastapi`, `react`, `typescript`, `sqlite`, `leaflet`, `claude-code`, `ai-assisted-development`.
- Przypięty README z GIF-em, `social preview` (zrzut ekranu z projektu graficznego), włączone Issues, ustawiony website (jeśli będzie demo).
- Repo zakłada Janek; ja przygotowuję pliki i polecenia, publikację (push, ustawienia repo) wykonujemy po jego zgodzie.

### 8.6 Wpływ na harmonogram
Testy ≥ 90% i CI dodają ok. 25–30% czasu. Dlatego: (a) testy piszemy równolegle z kodem, nie na końcu; (b) subagent `test-writer` pracuje na gotowych modułach równolegle z kolejnym krokiem; (c) w piątek dochodzi „Krok 0b”: Makefile, CI, pre-commit, pliki agentowe, szkielet testów (≈ 1,5 h); (d) niedziela rano zamiast nowych funkcji: domknięcie progów, README, GIF. Drabina zakresu z sekcji 5 dalej obowiązuje: lepiej mniej funkcji z pokryciem niż więcej bez.

## 9. Zmiany po przeglądzie uwag (2026-11-13) — nadrzędne wobec sekcji 1–8
Pełne uzasadnienie i odpowiedź dla autora uwag: `docs/ODPOWIEDZ_NA_UWAGI.md`. Skrót:
- **Zakres P0/P1/P2** (P0: wybór przystanków → warianty z 0–1 przesiadką → porównanie → CRUD „Moje trasy”; P1: źródła czasu, live, reguły, szablonowe wyjaśnienia, najbliższe przystanki; P2: mapa, 2. przesiadka w UI, model AI). Kolejność prac w sekcji 5 obowiązuje w tej hierarchii.
- **Źródła czasu w API**: pole `source` = `scheduled` | `realtime` | `estimated` | `user_rule`; dojście zawsze „szacowane”; opóźnienia przenoszone na dalsze przystanki to „prognoza”, nie pomiar; tryb „tylko rozkład” oznaczony w UI.
- **Powiązanie live z GTFS (zweryfikowane na przystanku 116)**: API `departures` zwraca `routeId`, `tripId` (numer kursu w linii, np. 12) i `scheduledTripStartTime` w UTC (litera „Z”); trzeba przeliczyć na czas Warszawy i szukać `trip_id` GTFS o formacie `{routeId}{RRRRMMDD}{GGMM}_{tripId}_{routeId}-{serwis}` (sufiks serwisu nieznany z góry). Naiwne użycie godziny UTC dało błędny kurs (np. 17:59 zamiast 18:59), więc to osobny test jednostkowy.
- **Test RAPTOR**: porównanie z oraklem siłowym (pełne przeszukanie) na małym losowym rozkładzie.
- **Uproszczenia**: brak docker-compose/devcontainera, brak plików dla Cursora/Copilota, 2 subagentów, 2 komendy, 3 ADR, backend z progiem 90%, frontend bez bramki.
- Pytań do organizatorów nie wysyłamy; założenia trafiają do README („Założenia i ograniczenia”).

## 9a. Zmiany po recenzji niezależnego agenta (2026-11-13, noc)
Raport oceniony punkt po punkcie; wnioski wiążące dla kolejnych kroków:
- **Krok 3 (warianty) — reguła zamiast „deduplikacji po zestawie linii”.** Filtr pareto działa na trójce (godzina wyjścia ↓, przyjazd ↑, przesiadki ↑) i nie scala wariantów o tych samych liniach. Najwcześniejszy możliwy odjazd (to, co wybrałby użytkownik bez aplikacji) jest zawsze zwracany jako wariant bazowy, nawet jeśli zdominowany; wariant lepszy dostaje etykietę „Wyjdź później, dojedziesz tak samo”, gdy odjeżdża później, a dojeżdża nie później niż bazowy. Dopiero powyżej 4 wariantów usuwamy najmniej wartościowe.
- **Krok 4 (API).** Od początku: własne handlery wyjątków dające `{"error": {"code", "message"}}` (FastAPI domyślnie zwraca `{"detail": ...}`); `X-Client-Id` walidowany jako UUID; każde zapytanie o trasę i reguły ma warunek `client_id`; testy „inny klient dostaje 404”. Reguły `/rules` poza P0 (P1). Ścieżkę rozkładu bierzemy z `Settings.timetable_db_path`.
- **Krok 5 (live).** Opóźnienia NIE modyfikują posortowanych kolumn rozkładu (założenie o niewyprzedzaniu kursów w RAPTOR): wyszukiwanie idzie po rozkładzie statycznym, a opóźnienia nakłada warstwa oceny gotowych wariantów (przeliczenie dojazdu, wykonalności przesiadek i etykiety `source`). Dopasowanie kursów: `(route_id, trip_number, godzina startu w czasie Warszawy)` plus sprawdzenie dnia rozkładu i dnia poprzedniego (kursy nocne mają w `trip_id` datę i godzinę, które nie zgadzają się z dniem rozkładu). `RideLeg.service_date` i czyste `trip_id` (bez sufiksu) są po to, żeby to było możliwe.
- **Mapa (P2):** `shapes.txt` nie jest importowany do bazy (33 MB); przebieg wariantu rysujemy łamaną po kolejnych przystankach kursu.
- **Źródła startu i celu:** wywołujący wyznacza wszystkie przystanki w promieniu (np. 600 m) z czasem dojścia z odległości w linii prostej; przejścia między przystankami (≤ 300 m) nie są przechodnio domknięte (ADR 0002).
- **CI na Pythonie 3.12 i Node 22** nie było jeszcze uruchamiane (repozytorium powstanie na końcu). Ryzyko ograniczone: `mypy` sprawdza składnię i typy dla 3.12; wymagana wersja Node to 22.22+ (zależności testowe).

## 9b. Zmiany po recenzji nr 2 (2026-11-13, noc; stan po Krokach 3–6)
Naprawione i opisane w `docs/DZIENNIK_PRACY.md` oraz ADR 0003: przesunięcie dat odcinków wokół północy, zerwane przesiadki
w danych live, dopasowanie kursów nocnych, DST (konwencja GTFS), dokładne sekundy dojścia, walidacja identycznych
punktów w `/journeys`, wyścigi i ponawianie w wyszukiwarce, stan ładowania w edycji, limit równoległych żądań na liście
tras, adresy względne API, walidacja `:id` w routerze, `npm run build` w `make check`, cache kierunków kursów.

## 10. Pytania otwarte
1. Nazwa aplikacji (roboczo „Trasa Gdańsk”).
2. Czy AI ma wejść do MVP, czy zostaje na „jeśli starczy czasu”.
3. Imię i nazwisko do README/maila oraz nazwa konta GitHub.
4. Czy w repo ma być docker-compose.
