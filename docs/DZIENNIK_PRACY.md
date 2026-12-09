# Dziennik pracy (źródło sekcji „Jak wspierałem się AI” w README)

> Pliki `AUDYT_*`, `RAPORT_*` i `PROMPT_*` wymieniane w dzienniku to robocze materiały agentów, niedołączone do repozytorium.

Zasada: po każdym kroku dopisujemy wpis: data, co zrobiono, jakim narzędziem, jaką decyzję podjęto i dlaczego, co zweryfikowano ręcznie. Nie zapisujemy tu haseł, kluczy ani zawartości `.env`.

Narzędzia: Claude Code (Claude Sonnet 5.5) w aplikacji desktopowej Claude, skill `modern-web-guidance` (Google Chrome) do wytycznych frontendowych. Gemini 4 - review, testy, grafika

---

## 2026-11-13 (piątek) — przygotowanie

**Skill i środowisko**
- Zainstalowano skill `modern-web-guidance` z https://github.com/googlechrome/modern-web-guidance do `.claude/skills/`. Przed instalacją przejrzano repo (same pliki markdown, bez skryptów). Pominięto drugi skill `chrome-extensions`.
- Na maszynie nie było Node.js. Pierwsza próba `pacman -S nodejs npm` nie zadziałała (nieaktualna baza pakietów, 404 na mirrorach, zły podpis PGP). Rozwiązanie: `sudo pacman -Syu nodejs npm`. Efekt: Node 26.13.1, npm/npx 12.2.2. Test: `npx -y modern-web-guidance@latest search "modal dialog"` zwrócił listę wytycznych. Wniosek: przy Archu/CachyOS nie instalować pojedynczych pakietów ze starą bazą.

**Dokumenty**
- Utworzono `docs/PLAN.md` (opis, stos, architektura, API, algorytm, harmonogram, ryzyka), `PROMPT_PROJEKT_GRAFICZNY.md` (prompt dla agenta graficznego) i ten dziennik.

**Co zweryfikowano ręcznie (przez Janka)**
- Zatwierdzenie pobrania GTFS, instalacji Node i aktualizacji systemu. Pozostałe decyzje projektowe do zatwierdzenia (patrz „Pytania otwarte” w `docs/PLAN.md`).

---

**Dodatkowe wymagania jakościowe od Janka (wieczór)**
- Projekt ma pokazać znajomość współczesnej inżynierii z agentami: dopracowane pliki środowiskowe dla agentów, testy ≥ 90%, czysta struktura folderów, szczegółowe README i opis repo na GitHubie. Dodano do `docs/PLAN.md` sekcję 8 (pliki agentowe, testy, CI, README, opis repo, wpływ na harmonogram).
- Decyzja: `CLAUDE.md` w repo będzie napisany dla repo (bez prywatnych ścieżek i notatek o innych projektach); obecna wersja robocza zostaje notatnikiem, prywatne rzeczy trafią do `CLAUDE.local.md` w `.gitignore`. Powód: pliki agentowe będą publiczne i oceniane.

**Przegląd uwag do planu (wieczór)**
- Jan dostał dokument z uwagami do planu. AI przeczytało go i oceniło punkt po punkcie; wnioski wdrożone w `docs/PLAN.md` (sekcja 9) i opisane w `docs/ODPOWIEDZ_NA_UWAGI.md` (gotowa wiadomość, tabela decyzji, odpowiedzi na pytania A–G).
- Przyjęto: zawężenie zakresu do P0/P1/P2, uczciwe nazewnictwo algorytmu (podstawowy RAPTOR w oknie czasowym, nie wersja zakresowa), rozróżnienie źródeł czasu (`scheduled/realtime/estimated/user_rule`), uproszczenie narzędzi agentowych, test algorytmu z oraklem siłowym.
- Odrzucono lub zmieniono: „najbliższe przystanki” zostają w P1 (wymaganie użytkownika), nie P2; próg pokrycia 90% zostaje dla backendu (frontend bez bramki).
- Weryfikacja na danych (nie z pamięci): po restarcie systemu katalog tymczasowy został wyczyszczony, więc GTFS pobrano ponownie (ten sam plik, 25 819 865 B). Test powiązania odjazdów live z kursami GTFS dla przystanku 116: API zwraca czasy w UTC; pierwsze, naiwne dopasowanie (godzina UTC jako lokalna) wskazało zły kurs; poprawne dopasowanie wymaga przeliczenia na czas Warszawy i zgadza się z godziną przejazdu w `stop_times`. Wniosek: dopasowanie live↔GTFS wykonalne, ale wymaga testu jednostkowego strefy czasowej. Zasada na przyszłość: nie ufać etykietom stref czasowych w API bez sprawdzenia na przykładzie.

## 2026-11-13 (wieczór) — Krok 0: szkielet repozytorium

- **Zrobiono (Claude Code):** struktura `backend/` (FastAPI, `create_app`, CORS z konfiguracji, `/api/v1/health`, warstwy `api/schemas/services/repositories/models/clients`), `frontend/` (Vite + React 19 + TypeScript, Vitest, oxlint, Prettier), `Makefile` z jednym punktem wejścia, `.pre-commit-config.yaml`, `.editorconfig`, `.gitignore`, workflow CI (backend: ruff, mypy, pytest z progiem 90%; frontend: lint, format, typy, testy, build), pliki agentowe (`CLAUDE.md`, `AGENTS.md`, `.claude/settings.json`, hook formatujący, 2 subagenci, 2 komendy), szkielet README.
- **Decyzje:** prywatny notatnik roboczy został przeniesiony do `CLAUDE.local.md` (w `.gitignore`), a `CLAUDE.md` napisano od nowa dla repo. Powód: pliki agentowe będą publiczne i oceniane, nie mogą zawierać prywatnych ścieżek ani wzmianek o innych projektach. Uprawnienia agenta to allowlista konkretnych komend (`make *`, `npm run *`, tylko `npx -y modern-web-guidance@latest *`), `git commit`/`git push` zablokowane. Szkielet frontendu z oficjalnego szablonu Vite (oxlint zamiast ESLint, TypeScript 7), bez dopisywania własnych narzędzi.
- **Zweryfikowano komendami:** `make check` przechodzi (ruff, mypy strict, oxlint, tsc, 5 testów backendu z pokryciem 100%, 1 test frontendu, build). Ręcznie uruchomiono API i sprawdzono `curl`-em: `/api/v1/health` zwraca 200, nagłówek CORS dla `http://localhost:5173`. Hook formatujący wywołany ręcznie, kończy się kodem 0.
- **Do poprawy / zauważone:** `fastapi.testclient` zgłasza ostrzeżenie o przestarzałym użyciu `httpx` z Starlette (do sprawdzenia, czy przejść na `httpx2`). Brak `LICENSE` (potrzebne imię i nazwisko autora). Repozytorium git jeszcze nie zainicjowane, więc `pre-commit` nie był uruchamiany.

## 2026-11-13 (wieczór) — Krok 1: import rozkładu GTFS do SQLite

- **Zrobiono (Claude Code):** `app/services/gtfs_import.py` (import ZIP → SQLite (`stop_times` czytane strumieniowo, paczkami po 50 000 wierszy): przystanki z nazwą bazową bez numeru słupka, linie, kursy z numerem kursu i godziną startu wyciągniętymi z `trip_id`, czasy przejazdu w sekundach od północy, dni kursowania, przejścia piesze ≤ 300 m, tabela `meta`), `app/services/geo.py` (haversine), `app/clients/gtfs_source.py` (adres paczki z CKAN i pobieranie), `app/cli/build_timetable.py` oraz `make data`, 31 nowych testów na sztucznym mini-GTFS, `docs/adr/0001-baza-rozkladu.md`, `LICENSE` (MIT, Jan Pająk). Git zostaje na koniec: jedno publikowane repozytorium (decyzja Jana, commity nie są oceniane).
- **Decyzje:** tylko `calendar_dates` z `exception_type=1` (brak `calendar.txt`); kursy po północy jako wartości > 86 400 s; `can_board`/`can_alight` z `pickup_type`/`drop_off_type` (pierwszy przystanek nie pozwala wysiąść, ostatni wsiąść); zapis atomowy przez plik `.tmp`, żeby błąd nie niszczył starej bazy; zależność od `stop_times` liczona strumieniowo, więc bez ładowania 131 MB do pamięci.
- **Zweryfikowano komendami:** `make check` zielony (52 testy backendu, pokrycie 100%, mypy strict, ruff). Na prawdziwym GTFS (zapisanym poza repo): import trwa ok. 7 s, baza ma 99 MB; 1624 przystanki, 93 linie, 95 520 kursów, 2 278 098 czasów, 5562 przejścia pieszych (średnio 149 m, maks. 18 sąsiadów), rozkład 13–27.11.2026. Kontrola ręczna: kurs `199202611131859_12_199-07` na przystanku 116 jest o 19:29, zgodnie z odpowiedzią API live sprzed godziny; żaden kurs nie ma pustego `trip_number`; 571 grup słupków, żadna nie rozciąga się na więcej niż 600 m; 61 245 czasów przyjazdu w godzinach ≥ 24:00 (po stronie odjazdów 61 335), maks. 29:25.
- **Błędy w trakcie i poprawki:** pierwsza wersja testów używała `with sqlite3.connect()`, które nie zamyka połączenia (ostrzeżenia ResourceWarning) — zamieniono na `contextlib.closing`; mypy odrzucił nieistniejący typ `addinfourl` — zastąpiono `IO[bytes]`; ruff zgłosił długie linie i myślnik „–” w komunikacie — poprawiono.
- **Do zrobienia dalej:** Krok 2 (RAPTOR). Otwarte: ostrzeżenie `httpx`/`TestClient`.

## 2026-11-13 (noc) — Krok 2: algorytm RAPTOR

- **Zrobiono (Claude Code):** `app/services/timetable.py` (rozkład w pamięci: kursy zgrupowane we wzorce, indeks przystanek → wzorce, dojścia pieszo, wczytanie z SQLite dla dnia z kursami dnia poprzedniego i następnego przesuniętymi o ±24 h), `app/services/raptor.py` (podstawowy RAPTOR: rundy, bufor przesiadki, jedno dojście pieszo po przejeździe, odtwarzanie tras, wynik niezdominowany po liczbie przejazdów), `walk_seconds` w `geo.py` (4,5 km/h z narzutem 1,25 na krzywiznę ulic = ok. 1 s na metr, opisane jako szacunek), ADR 0002.
- **Weryfikacja algorytmu:** 17 testów scenariuszowych ręcznie napisanych, 9 testów rozkładu i wczytywania z bazy, oraz test z oraklem siłowym na 300 losowych rozkładach (porównanie etykiet w każdej rundzie i spójność połączeń). Kontrola mutacyjna: wprowadziłem 4 celowe błędy do `raptor.py` (bufor zawsze 0; wysiadanie bez sprawdzania `can_alight`; odwrócone porównanie kursów `candidate < trip_index`; warunek poprawy etykiety rozluźniony do `arrival <= current + 1000`) i każdy z nich oblał testy; kod przywrócony. UWAGA (korekta po recenzji): mutacja `<` → `<=` w warunku poprawy etykiety NIE jest wykrywana, bo zmienia tylko wybór między remisami (te same czasy, inny kurs), więc dla etykiet jest równoważna; mutacja łączenia dojść pieszo (`current[stop] + seconds` zamiast `ride_arrivals[stop] + seconds`) przechodziła przez cały zestaw do czasu dodania testu z nieprzechodnimi dojściami (patrz wpis z recenzji).
- **Błąd znaleziony przez test z oraklem (mój, nie algorytmu):** pierwsze uruchomienie oblało seed 0: algorytm nie pokazywał przystanku osiągniętego „pojazdem, potem pieszo” z przystanku, który był też punktem startu. Przyczyna: w generatorze testowym zbiór startowy nie był zamknięty względem dojść pieszo, a algorytm (jak w literaturze) zakłada, że wywołujący liczy odległość do wszystkich pobliskich przystanków. Rozstrzygnięcie: zamknąłem punkty startu/celu względem dojść w teście i opisałem to założenie w dokumentacji (ADR 0002), zamiast zmieniać algorytm.
- **Pokrycie:** `make check` zielony, 679 testów backendu, pokrycie 100% (jedna gałąź obronna w `_reconstruct` wyłączona z pokrycia pragmą z uzasadnieniem w komentarzu: dla wyników z `extract_journeys` jest nieosiągalna). Zmieniono limit długości linii ruff z 100 na 110 (komentarze i docstringi po polsku).
- **Prawdziwe dane (rozkład ZTM, poniedziałek 16.11.2026):** wczytanie rozkładu trwa 0,4 s (524 wzorce, 18 390 kursów z trzech dni), wyszukiwanie ok. 10–12 ms. Przykłady: Wrzeszcz PKP → Politechnika, wyjście 08:00, tramwaj 12 z Klonowej, przyjazd 08:09. Dworzec Główny → Port Lotniczy: bezpośrednio linią 210 wyjście 08:21 przyjazd 09:01, a połączenie z dwiema przesiadkami (6 → 126 → 120) wyjście 08:04, przyjazd 08:55, czyli 6 minut wcześniej. To są wyniki wiarygodne, ale NIE porównywałem ich jeszcze z oficjalnym planerem ZTM; do zrobienia ręcznie przed oddaniem.
- **Do zrobienia dalej:** Krok 3 (okno czasowe, filtr pareto po godzinie wyjścia, różnorodność wariantów, etykiety). Otwarte: ostrzeżenie `httpx`/`TestClient`.

## 2026-11-13 (noc) — recenzja niezależnego agenta i poprawki

- **Jak:** drugi agent (tylko do odczytu) dostał prompt z `PROMPT_REVIEW.md` i przejrzał repozytorium; raport przekazał Jan. Każdy zarzut sprawdziłem sam, zanim go przyjąłem.
- **Potwierdzone i naprawione:**
  - `build_footpaths`: stała siatka 0,004° ma na szerokości Gdańska tylko ok. 260 m szerokości (nie 300 m), więc pomijała pary w osi wschód-zachód. Sprawdzone na prawdziwych przystankach: 5562 pary zamiast 5584 (22 brakujące, w tym 266, 287 i 295 m). Poprawka: osobne rozmiary komórek dla szerokości i długości geograficznej (z uwzględnieniem cos szerokości), `floor` zamiast `int`. Po poprawce 5584 = 5584, 0 brakujących; dodane testy: para 280 m w osi E-W i porównanie z wyszukiwaniem siłowym na 400 losowych punktach.
  - Mutacja `current[stop] + seconds` (łączenie dwóch dojść pieszo) przechodziła przez wszystkie testy, bo generator robił dojścia w kliki. Dodałem test z dojściami nieprzechodnimi (A–B–C): mutacja go oblewa. Zbiory startu/celu zostają domknięte w generatorze, ale opisane jako obowiązek wywołującego.
  - CLI nie łapał `GtfsDownloadError` ani `BadZipFile`; pobieranie nie było atomowe. Poprawione (plik `.tmp`, błędy opakowane w `GtfsDownloadError`/`GtfsImportError`) i przetestowane.
  - Ścieżki domyślne zależały od katalogu roboczego. Teraz liczone od katalogu `backend/`, dodane `TIMETABLE_DB_PATH`.
  - `trip_id` z sufiksem `@RRRRMMDD` utrudniłby dopasowanie danych live. Teraz `trip_id` jest czysty, a dzień rozkładu leży w `Trip.service_date` i `RideLeg.service_date`.
  - Dziennik zawyżał skuteczność kontroli mutacyjnej (patrz korekta wyżej), a dokumenty miały nieaktualny status, `rRAPTOR`, `ESLint`, wzmianki o `CONTRIBUTING.md` i prywatnych zasobach. Poprawione.
  - Testy: oracle generuje teraz kilka wzorców jednej linii, a `check_journey` sprawdza, że odcinek to prawdziwy kurs z rozkładu, a pierwszy odjazd jest po dojściu z punktu startu; nowe testy: puste źródła/cele, `max_rounds=0`, dwa kursy o tej samej godzinie, przesiadka pieszo między słupkami, `pickup_type`/`drop_off_type` 2 i 3, uszkodzone ZIP, brakująca kolumna, zła data w `load_timetable`, `walk_seconds`, ścieżki w konfiguracji.
  - Poprawione drobiazgi: hook formatujący (ścieżki względne), lista `deny`, `lang`/`title` w `index.html`, wersja Node i krok budowy danych w README.
- **Przyjęte jako wymagania dla kolejnych kroków (sekcja 9a w `docs/PLAN.md`):** reguła pareto + wariant bazowy zamiast deduplikacji po zestawie linii (zarzut o sprzeczności planu z przykładem demo był słuszny); format błędów API, UUID i izolacja po `client_id` od początku Kroku 4; opóźnienia live jako warstwa oceny gotowych wariantów (nie zmieniamy posortowanych kolumn rozkładu); dopasowanie kursów live z uwzględnieniem kursów nocnych.
- **Nie przyjęte / zmienione:** zarzut o oracle „bez nieprzechodnich dojść” rozwiązałem celowanym testem, a nie zmianą generatora, bo oracle celowo porównuje algorytm na zbiorach domkniętych (założenie algorytmu). Nie importuję `shapes.txt` (mapa to P2, łamana po przystankach). Ostrzeżenie `httpx`/`httpx2` zostaje otwarte: próba instalacji nieznanego pakietu zasugerowanego przez komunikat ostrzeżenia została zablokowana, więc czeka na decyzję Jana.
- **Co dalej sprawdzić:** porównać 3–5 tras z oficjalnym planerem ZTM; przeczytać regulamin danych ZTM; przed publikacją przejrzeć listę kontrolną z raportu.

## 2026-11-13 (noc) — Kroki 3, 4, 5, 6: warianty, API, dane live, frontend

- **Krok 3 (`journey_search.py`):** warstwa nad RAPTOR: uruchomienia dla każdej minuty z odjazdami w oknie, filtr pareto (wyjście ↑, przyjazd ↓, przesiadki ↓), wariant bazowy i etykiety (`baseline`, `earliest_arrival`, `fewest_transfers`, `leave_later`), poszerzanie okna, szacunek dojścia pieszo. Na prawdziwym rozkładzie Dworzec Główny → Port Lotniczy o 8:00: wyjście 8:06 daje ten sam przyjazd 8:55 co wyjście 8:04 (etykieta „wyjdź później”), a bezpośrednia linia 210 (wyjście 8:21, 9:01) ma etykietę „najmniej przesiadek”. Wyszukiwanie ok. 0,6 s.
- **Błąd w moich testach, nie w kodzie:** kilka testów miało kursy tej samej linii wyprzedzające się (wzorzec z `route_id="R"`), co łamie założenie RAPTOR i dawało dziwne wyniki. Naprawiłem dane testowe (osobne linie) zamiast zmieniać kod. Drugi błąd w testach: oczekiwałem, że wariant „później i dojeżdża później” jest zdominowany, a nie jest (to kompromis); poprawiłem oczekiwanie.
- **Krok 4 (API):** `/meta`, `/stops/search` (grupy słupków, bez względu na polskie znaki), CRUD `/routes` z `X-Client-Id` (UUID) i izolacją po kliencie, `/routes/{id}/journeys`, `/journeys`; jednolity format błędów `{"error": {...}}`; limit 50 tras na klienta; zegar aplikacji wstrzykiwany (test zależny od „teraz” wyszedł jako pierwszy błąd: dziś mieści się w testowym zakresie rozkładu). Warstwy: `api` → `services` → `repositories` (SQLModel) dla danych użytkownika, `sqlite3` tylko do odczytu dla rozkładu.
- **Krok 6 (frontend):** React + TypeScript: Moje trasy (lista z godziną wyjścia), szczegóły trasy z banerem „Kiedy wyjść” i wariantami (rozwijana oś czasu), edytor trasy z polem wyboru przystanku (combobox z klawiaturą), wyszukiwarka z zapisem trasy, wybór czasu (teraz / za 15 min / dowolny), stany ładowania, błędu i pusty, jasny i ciemny motyw (`color-scheme`, `light-dark()` z zapasem), `prefers-reduced-motion`. Skill `modern-web-guidance` (retrieve: `dark-mode`, `validate-input-after-interaction`, `spinner`) wpłynął na tokeny kolorów, `<meta name="color-scheme">`, komunikaty błędów z ikoną i tekstem oraz skeleton z `role=status`. Przejście sprawdzone w przeglądarce na prawdziwych danych: wyszukanie, zapis trasy, lista, szczegóły.
- **Krok 5 (dane live):** klient API ZTM z cache 15 s i równoległym pobieraniem, dopasowanie kursów po (linia, numer kursu, dzień i godzina startu przeliczona z UTC), nakładka na gotowe warianty (zasady w ADR 0003). Sprawdzone na żywym API: dla linii 210 kurs dopasowany, status `realtime`, opóźnienie 0.
- **Testy:** backend 808 testów, pokrycie 99,7% (próg 90%); frontend 83 testy, pokrycie 99,1%. W trakcie naprawiłem własne wycieki połączeń SQLite w fixture’ach (ostrzeżenia ResourceWarning) przez jawne zamykanie silnika.
- **Zablokowane przez środowisko:** instalacja `httpx2` (sugerowanego przez ostrzeżenie Starlette) została odrzucona przez klasyfikator uprawnień; ostrzeżenie zostaje do decyzji Jana.
- **Do zrobienia:** README końcowe z GIF, porównanie 3–5 tras z oficjalnym planerem ZTM, regulamin danych ZTM, reguły użytkownika (P1), najbliższe przystanki (P1), mapa (P2), recenzja agenta, publikacja.

## 2026-11-13 (noc) — recenzja nr 2 (po Krokach 3–6) i poprawki

- **Jak:** raport drugiego agenta (tylko do odczytu). Każdy zarzut sprawdziłem sam; mutanty zweryfikowałem własnymi kopiami plików w katalogu tymczasowym.
- **Potwierdzone i naprawione:**
  - **Daty odcinków wokół północy (wysoki):** czasy kursów z dnia poprzedniego/następnego są już przesunięte względem dnia zapytania, a prezenter doklejał jeszcze ich `service_date`, więc odcinek miał datę o ±1 dzień inną niż godzina wyjścia. Teraz wszystkie czasy liczone względem dnia zapytania. Testy regresyjne na API (kurs z dnia poprzedniego po 00:00 i kurs następnego dnia o 00:10).
  - **Zerwana przesiadka (wysoki):** po opóźnieniu zapas < 0 nie był rozróżniany od „zagrożonej”, a czas podróży był sztucznie skracany. Dodałem `transfer_missed`, pomijanie wariantów z zerwaną przesiadką (gdy zostaje wykonalny), brak rekomendacji takiego wariantu w banerze i czytelny komunikat w UI.
  - **DST (niski):** godziny rozkładu liczę wg konwencji GTFS (południe minus 12 h), czyli w dni zmiany czasu nie powstają nieistniejące czasy lokalne; testy dla 29.03 i 25.10.2026. Zapas przesiadki liczony z dokładnych sekund dojścia (nowe pole `seconds`), nie z zaokrąglonych minut.
  - **Kursy nocne w danych live (podejrzenie, wysoki):** sprawdziłem na prawdziwej bazie: 1575 kursów startuje po północy i ma w `trip_id` datę dnia rozkładu, a API live podaje rzeczywistą datę startu (następny dzień), więc takie kursy nie dopasowywały się. Dopuściłem dzień następny dla startów przed 6:00; testy dopasowania.
  - **Frontend:** wyścig i ponawianie w wyszukiwarce (anulowanie poprzedniego żądania, ponawianie dokładnie tego samego wyszukiwania), walidacja identycznych punktów (też w `GET /journeys`: 422 `same_place`), stan ładowania w edycji trasy, limit 2 równoległych wyszukiwań na liście tras, względny `VITE_API_URL`, walidacja `:id` w adresie (strona „nie znaleziono”), strażnik w `useAsync`.
  - **Testy:** 6 mutantów z recenzji i własnych (stara data odcinka, brak `abs` w horyzoncie live, kubełek nadpisujący, `MIN_LATER_S=600`, niewykrywana zerwana przesiadka, brak dopasowania nocnych) jest teraz zabijanych; pokryte brakujące gałęzie (`journey_service`, `database`).
  - **Dokumenty:** `make check` uruchamia teraz też `build`; poprawione kody błędów w `CLAUDE.md`, zdublowany opis stanu, wzmianka o poszerzaniu okna w README; usunięty zbędny `backend/scripts/build_timetable.py`; dopisane punkty do ADR 0003 (kubełkowanie, zerwane przesiadki, kursy nocne, GTFS, limit 4 h).
- **Sprawdzone, ale mniej groźne niż w raporcie:** „kilka sekund dla pustego wyszukiwania”: na prawdziwej bazie zmierzyłem najwyżej ok. 1,2 s dla okna 120 min (120 uruchomień RAPTOR); i tak dodałem górną granicę poszerzania okna (4 h). Blokada katalogu podczas wczytywania rozkładu dnia zostaje (rzadkie, jednorazowe, ok. 0,4 s); cache kierunków kursów usuwa większość otwarć SQLite.
- **Nie przyjęte / odłożone:** test spójności mocków frontendu ze schematem OpenAPI (koszt większy niż zysk przy dwóch dniach); „W pobliżu”, mapa i model AI zostają poza zakresem (zgoda z rekomendacją recenzenta); weryfikacja CI na Pythonie 3.12/Node 22 czeka na repozytorium.
- **Liczby po poprawkach:** backend 830 testów, pokrycie 99,9%; frontend 98 testów, pokrycie 98%; `make check` zielony (z buildem).

## 2026-11-13 (noc) — dokończenie backendu: reguły, w pobliżu, pojazdy, wyjaśnienia

- **Polecenie Jana:** najpierw ma działać cały backend i wszystkie funkcje, design dopiero potem; nagranie MP4 tuż przed publikacją, git na samym końcu.
- **Reguły użytkownika** (`penalty`, `avoid`, `prefer`; CRUD `/routes/{id}/rules`, izolacja po kliencie, kasowanie razem z trasą, limit 20). Pierwsza implementacja nakładała korektę na gotowy wynik i test od razu pokazał, że to nie działa: RAPTOR zwraca tylko najwcześniejszy przyjazd na liczbę przejazdów, więc wolniejsza alternatywa po nałożeniu kary nigdy się nie pojawiała. Przerobiłem to na przekształcenie rozkładu przed wyszukiwaniem (kary opóźniają przyjazdy, `avoid` wyłącza kursy, z awaryjnym powrotem i ostrzeżeniem); `prefer` został bonusem tylko do kolejności i etykiety. Uzasadnienie w ADR 0004.
- **Najbliższe przystanki i tablica odjazdów:** `/stops/nearby` (słupki z liniami i trzema najbliższymi odjazdami, z opóźnieniem na żywo, gdy kurs się dopasuje) i `/stops/{id}/departures`. To oryginalna idea Jana: skąd odjedzie, którą linią i za ile.
- **Pozycje pojazdów:** `/vehicles?lines=` (cache 4 s) do mapy; **ścieżka odcinka** (`path`: przystanki po drodze z godzinami); **szablonowe wyjaśnienia** wariantów (`explanation`), deterministyczne, bez modelu AI.
- **Sprawdzone na prawdziwych danych i żywym API:** w pobliżu Dworca Głównego odjazdy z linią, kierunkiem, minutami i jednym kursem dopasowanym na żywo; 12 pojazdów linii 210 i 6; kara +15 min dla linii 210 zmieniła jej przyjazd z 09:01 na 09:16 i oznaczyła go `user_rule`, a pozostałe warianty zostały bez zmian.
- **Testy:** backend 888 testów, pokrycie 99,9%; frontend 100 testów (typy i klient API zsynchronizowane z nowymi endpointami, ekrany jeszcze nie).
- **Do zrobienia:** ekrany frontendu (reguły, w pobliżu, mapa) i poprawa designu; porównanie z planerem ZTM; regulamin danych; nagranie MP4; recenzja; git na końcu.

## 2026-11-13 (noc) — mapa jako pierwszy widok, miejsca zamiast przystanków, nocne kontrole

- **Polecenie Jana:** dokończyć resztę funkcji i testów; pierwszym widokiem ma być mapa (jak w autobusy2), start
  domyślnie z lokalizacji, cel jako nazwa miejsca lub ulicy; przygotować prompt dla agenta graficznego i pomysł na testy na VPS.
- **Backend:** geokoder Photon przez backend (`/places/search`, `/places/reverse`, ADR 0005) z awaryjnym powrotem do
  przystanków, `/stops/in-bounds`, `/vehicles` z obszarem mapy. Rzeczywista odpowiedź Photona sprawdzona na żywo
  („Galeria Bałtycka” → właściwy obiekt). Przystanki OSM odfiltrowane (duplikowałyby ZTM). Reverse: adres przed obiektem,
  bo pierwsze kliknięcie w mapę dało nazwę „WK” (przypadkowy obiekt obok).
- **Frontend:** `MapPage` + `MapView` (Leaflet), automatyczne wyszukiwanie po wyborze startu i celu, wybór wariantu rysuje
  go na mapie, pojazdy linii wariantu lub wszystkie w widoku, przystanki od zoomu 15, „Moje trasy” pod `#/trasy`.
  Usunąłem `SearchPage` (zastąpiona mapą). W przeglądarce na prawdziwym API: trasa z Dworca Głównego do Galerii Bałtyckiej
  narysowana, pojazd linii 6 na mapie; mobilny układ jako dolny arkusz. **Błąd znaleziony w przeglądarce, nie w testach:**
  `main` w układzie flex z `margin: 0 auto` miał szerokość 0, więc mapa była niewidoczna (jsdom tego nie wykrywa).
- **Nocne kontrole** (`app/cli/nightly.py`, `deploy/nightly/`, `docs/NOCNE_TESTY.md`): niezmienniki wyniku na 20 tys. losowych
  zapytań, oracle na 20 tys. rozkładów (`ORACLE_SEEDS`), monitor API ZTM, test geokodera. Pierwszy bieg na prawdziwych danych:
  150 zapytań, 0 naruszeń, p50 210 ms, p95 790 ms. Przy pisaniu kontroli złapałem własne błędy: losowanie godzin w UTC
  zamiast w czasie Warszawy (zapytania poza rozkładem) i zapis do zamkniętego pliku; oba pokryte testami.
- **Prompt dla agenta graficznego:** `PROMPT_GRAFIK_MAPA.md` (z listą nazw dostępnościowych, których testy nie mogą stracić).
- **Liczby:** backend ~920 testów, pokrycie 99,9%; frontend 131 testów, pokrycie ok. 97%; `make check` zielony.
- **Nie zrobione / do decyzji:** uruchomienie nocnych kontroli na VPS (wymaga wgrania projektu i zgody Jana na dostęp);
  nowy design (agent graficzny); porównanie z planerem ZTM; regulamin danych.

## 2026-11-13 (noc) — pełne testy przez agenta i poprawki

- **Jak:** niezależny agent przeszedł całą aplikację wg `PROMPT_TESTY_AGENTA.md` (plan punkt po punkcie, API, przeglądarka
  w trzech rozmiarach, oracle 10 tys. przypadków, `nightly`, 7 mutantów, czysta instalacja). Raport poza repo
  (`~/Pobrane/raport_testow.md`). Każdy zarzut sprawdziłem sam przed poprawką.
- **Potwierdzone i naprawione:**
  - **Duplikat wariantu** (`Topazowa → Łucznicza`, 19.11 14:48): odtworzony na prawdziwej bazie. Ten sam kurs wychodził dwa razy,
    bo dojście „wysiadka → sąsiedni słupek → cel” było dwoma odcinkami pieszymi, a „wysiadka → cel” jednym, z tym samym
    łącznym czasem. `merge_walks` w `journey_search.py` scala kolejne dojścia przed porównaniem wariantów; testy jednostkowe.
  - **Lokalizacja poza obszarem ZTM** wpisywała się jako start i przesuwała mapę (np. do Warszawy). Teraz nie jest startem,
    mapa zostaje nad Gdańskiem, a komunikat zostaje; to samo dla przycisku lokalizacji. Testy w `MapPage.test.tsx`.
  - **Brak ekranów reguł i „w pobliżu”** (API było, UI nie): sekcja „Twoje reguły” na stronie trasy (`RulesSection`,
    dodawanie, zmiana, usuwanie, walidacja jak w API, przeliczenie wariantów po zmianie) i panel „Przystanki w pobliżu” na
    mapie, zanim wybierzesz cel (`NearbyStops`). Karta wariantu pokazuje chip „Twoja reguła”, notatki reguł i szablonowe
    wyjaśnienie; `rules_note` jest widoczne; pole miejsca mówi, gdy działa tylko wyszukiwanie przystanków.
  - **`/places/reverse` poza Trójmiastem** pytał Photona o dowolny punkt (np. Paryż). Teraz zwraca 404 bez zapytania do serwisu.
  - **Cele dotykowe < 44 px** na telefonie: `--target-size` (36 px myszą, 44 px przy `pointer: coarse`) dla małych przycisków,
    marki, przełączników i kontrolek zoomu Leafleta (te wymagały wyższej specyficzności, bo CSS Leafleta ładuje się później).
  - **Dokumenty:** `GEOCODER` w README i `.env.example`, liczba ADR w planie, opis w README, gdzie w UI są reguły i „w pobliżu”.
- **Znalezione przy okazji:** komunikat błędu wewnątrz `<label>` doklejał się do nazwy pola dla czytnika ekranu; test to wykrył,
  błędy są teraz poza etykietą i połączone przez `aria-describedby` (wg wytycznych `modern-web-guidance`: forms, form-factor-adaptation).
- **Sprawdzone w przeglądarce na prawdziwych danych:** „Przystanki w pobliżu” przy Dworcu Głównym z odjazdami na żywo; zapis
  trasy do Portu Lotniczego i reguła „126: +15 min” dodana formularzem (warianty przeliczone, chip i notatka widoczne);
  lokalizacja w Warszawie nie przesuwa mapy; na telefonie przyciski i zoom mają 44 px.
- **Nie zmienione:** kolejność tras ręcznie (plan wspominał, nie jest w zakresie P0) .
- **Usunięte na polecenie Jana:** niepodłączony katalog `frontend-redesign/` (wcześniejszy wariant od agenta graficznego).
- **Liczby:** backend 923 testy, pokrycie 99,9%; frontend 152 testy, pokrycie ok. 97,5%; `make check` zielony.

## 2026-11-13 (noc) — nocne kontrole na VPS

- **Polecenie Jana:** wgrać projekt na VPS na jedną noc, rano zebrać wyniki, skasować i wyciągnąć wnioski.
- **Jak:** na serwerze brak `python3-venv`, a instalowanie pakietów systemowych na produkcji (gdzie działają inne aplikacje Jana) to
  niepotrzebna zmiana, więc kontrole działają w osobnym kontenerze (`deploy/nightly/Dockerfile`, wzorem konwencji serwera: limit
  pamięci 768 MB, 1 CPU, niski priorytet). Skopiowany tylko kod (544 KB, bez `.env`, danych i środowiska).
- **Pomiar przed decyzją o limicie:** rozkład jednego dnia to ok. 55 MB w pamięci (cache 3 dni ok. 200 MB), więc 768 MB wystarcza;
  kontener po starcie zużywał ok. 72 MB.
- **Próba generalna** (150 rozkładów, 100 zapytań, 1 min monitoringu): wszystkie 5 kontroli zakończone kodem 0, GTFS pobrany z serwera,
  geokoder 8/8. Przy limicie 1 CPU zapytania są wolniejsze niż na laptopie (mediana 700 ms zamiast 210 ms), więc 20 tys. zapytań potrwa ok. 4 godz.
- **Wyniki nocnego biegu** (22:08–05:00, logi: `~/Pobrane/nocne_logi_2026-11-14/`, poza repo):
  - `oracle` 20 000 rozkładów (zakres ziaren przesunięty): **0 rozbieżności**; pełny zestaw testów po świeżym GTFS: **zielony**;
    geokoder: **8/8** znanych miejsc.
  - `journeys` 20 000 zapytań: 19 936 odpowiedzi, 0 wyjątków, mediana 482 ms (1 CPU, kontener), p95 1,35 s, max 10,5 s,
    **10 naruszeń**, z dwóch przyczyn:
    1. **7× duplikat wariantu (prawdziwy błąd).** Dwa połączenia tymi samymi kursami i o tych samych godzinach różniły się tylko
       przystankiem przesiadki (wysiadka o jeden przystanek wcześniej + dojście pieszo), więc na liście były dwie identyczne karty.
       Naprawa: `_collapse_transfer_points` zostawia z takich połączeń to z najkrótszym dojściem (test jednostkowy).
       To inny przypadek niż scalone wcześniej dojścia (`merge_walks`), więc obie poprawki są potrzebne.
    2. **5× „dojeżdża nie później niż odjeżdża” (fałszywy alarm kontroli).** Sąsiednie przystanki mają w GTFS tę samą minutę, więc
       przejazd o zerowym czasie jest poprawny. Kontrola sprawdza teraz tylko przyjazd *przed* odjazdem.
  - `live` 7 godzin (840 rund): 0 przerw API, format i strefa czasu poprawne, **34 rundy z pustą listą pojazdów** wyłącznie między
    1:10 a 1:27 czasu lokalnego (feed ZTM pusty przez ok. 17 minut, potem wrócił do ok. 50 pojazdów). Aplikacja zachowała się
    poprawnie (zwraca pustą listę, mapa bez pojazdów), ale monitor zgłaszał to jako błąd. Nocą (1:00–4:30) pusty feed nie jest już
    alarmem; nie wiemy, czy to przerwa w ruchu, czy luka w danych ZTM, i tego z samych logów nie da się rozstrzygnąć.
  - Po poprawkach wszystkie 10 zapytań z naruszeniami jest czystych; backend 924 testy, `make check` zielony.
- **Sprzątanie VPS (na polecenie Jana):** usunięto kontener, obraz, katalog `~/trasa-nightly` i cache budowania Dockera (2,8 GB, w tym
  cache wcześniejszych buildów innych aplikacji; skrypt `app-reload.sh` i tak czyści go co 72 h). Pozostałe kontenery działały bez przerwy.

## 2026-11-13 (wieczór) — przebudowa wizualna „Baltic Glass HUD”, animacje tras i widżety pojazdów

- **Co zmieniono:** przeprojektowano warstwę wizualną frontendu przy zachowaniu pełnoekranowej mapy i wszystkich ról/etykiet dostępności:
  - **Szklane pływające panele i gradienty (`frontend/src/index.css`, `App.tsx`, `MapPage.tsx`, `PlaceField.tsx`, `VariantCard.tsx`, `JourneysView.tsx`):** półprzezroczyste powierzchnie z `backdrop-filter: blur(...) saturate(...)`, miękkie obramowania, gradientowe akcenty inspirowane paletą GoGdańsk Swiss (`#0B3B66`, `#D62828`, `#0E6B5E`/`#4FD1BC`), geometryczne logo SVG `BrandMark`, zgrupowana karta trasy `Skąd → Dokąd` z pionową osią i przyciskiem zamiany, gradientowy baner „Kiedy wyjść”, trójstanowy mobilny arkusz dolny (`.planner--peek`/`--half`/`--full`) obsługujący klik i gest pionowy oraz ciemny tryb z przyciemnionymi kafelkami OSM i fallbackami `@supports` / `forced-colors` / `prefers-contrast`.
  - **Animowane trasy i płynny ruch pojazdów (`frontend/src/components/MapView.tsx`):** trójwarstwowe odcinki trasy (obrys, kolorowy rdzeń, animowany przepływ CSS `.route-flow` dla autobusu/tramwaju/dojścia pieszego + punkty przesiadkowe), pulsujący znacznik lokalizacji i płynna interpolacja współrzędnych pojazdów w `requestAnimationFrame` (`easeOutCubic`, `1600 ms`, z poszanowaniem `prefers-reduced-motion: reduce`) bez odtwarzania węzłów `.map-vehicle`.
  - **Widżety stanu i telemetria pojazdów (`frontend/src/lib/vehicleTelemetry.ts`):** pływające mikro-widżety nad pojazdami na mapie (punktualność i prędkość / postój z wygaszaniem w gęstym widoku poniżej zoom 14) oraz klikalne szklane karty popup z linią, kierunkiem jazdy, opóźnieniem, prędkością, azymutem i świeżością odczytu (z bezpiecznym składaniem DOM bez `innerHTML`).
- **Weryfikacja w przeglądarce:** sprawdzone w headless Chromium na żywych danych (`1280×800` jasny/ciemny, `#/trasy` oraz `390×844` mobilny; brak błędów konsoli/wyjątków i poziomego przewijania; po pierwszej inspekcji poprawiono autopanowanie karty pojazdu nad panelem planera, jednowierszowy nagłówek mobilny nad pełnym arkuszem oraz odstęp kontrolek zoomu od atrybucji OSM).
- **Testy zachowania:** nowe testy jednostkowe i komponentowe w `vehicleTelemetry.test.ts`, `MapView.test.tsx` i `MapPage.test.tsx`.

## 2026-11-14 (rano) — pełny audyt projektu (bez poprawek)

- **Polecenie Jana:** przetestować całość, przejrzeć kod, sprawdzić działanie i wygląd, a zamiast poprawiać spisać plan poprawek.
- **Narzędzie:** Claude Code (jedna sesja, bez subagentów). Przeczytany cały `backend/app` i `frontend/src`, `make check`, `curl` na żywe API,
  przeglądarka wbudowana (desktop, telefon 375×812, tryb ciemny) na prawdziwych danych ZTM; dla podglądu dodany `.claude/launch.json`
  (konfiguracja serwerów deweloperskich dla podglądu, bez wpływu na aplikację).
- **Wynik:** `make check` zielony (backend 924 testy, 99,84 %; frontend 159, 97,98 %). Główna ścieżka działa. Raport i plan: `AUDYT_2026-11-14.md`
  (34 punkty w 5 krokach, z plikami i liniami). Najważniejsze znaleziska: `.env` nie jest wczytywany (uvicorn bez `--env-file`, brak dotenv),
  pola „Linia” i „Notatka” w formularzu reguły bez `type` są niestylowane (CSS styluje tylko `input[type=…]`), brak handlera `Exception`
  w `errors.py` (500 poza formatem `{"error":…}`), klient live nie pamięta awarii (każde zapytanie czeka na timeouty), komunikat 503 zdradza
  ścieżkę bazy. UX: jeden wariant dostaje trzy etykiety porównawcze, „dla 1 odcinków”, nazwa zapisanej trasy dubluje podtytuł, stan planera
  nie przeżywa odświeżenia, atrybucja OSM w trybie ciemnym słabo widoczna. Repo: zdublowany skill w `.agents/skills` (2,3 MB), bezwzględna
  ścieżka w `.codex/hooks.json`, pre-commit z `ruff v0.9.10` przy 0.17.5 w venv.
- **Decyzja:** zgodnie z poleceniem nic nie poprawiono; plan ma kolejność: błędy → UX widoczne w demo → porządek backendu → frontend → repo/dokumenty.
- **Sprawdzone ręcznie:** wyszukanie Dworzec → Port Lotniczy z danymi na żywo (sobota 07:08: jeden wariant 12 → 126, co potwierdza API także
  z oknem 90 min), zapis trasy, lista „Moje trasy”, strona trasy z sekcją reguł, 404, CORS odrzuca obcy origin, błędy 422 (`same_place`,
  `no_stops_near_origin`, `outside_timetable`, `validation_error`) i 400 (`missing_client_id`).
- **Recenzja planu (ten sam dzień):** Jan przyniósł osiem uwag do planu; siedem trafnych, jedna (C3, „pamięć”) z błędnym argumentem, ale słusznym
  wnioskiem (zmierzone: słownik kierunków 17 MB). Naniesione w `AUDYT_2026-11-14.md`, sekcja „Korekty po recenzji planu”: wykreślone D1 i D6
  (lazy dla widoku startowego to była moja pomyłka), odłożone B4 i C3, C1/C4 bez łamania kontraktu API, B3 uproszczone, B6 z dopasowaniem po
  numerze linii (na żywym feedzie 2/170 pojazdów miało `routeId` spoza GTFS), `.agents/skills/` zostaje jako celowa kopia dla innych agentów.

## 2026-11-14 — wdrożenie planu poprawek z audytu

- **Narzędzie:** Claude Code; pięć kroków z `AUDYT_2026-11-14.md`, po każdym lint i typy, na końcu `make check` i przeglądarka.
- **Wynik:** szczegóły w `RAPORT_POPRAWEK_2026-11-14.md`. Backend 949 testów (99,81 %), frontend 178 (97,97 % linii).
- **Decyzja poza planem:** czas przejazdu z pełnych minut widocznych na zegarach, bo zaokrąglanie w górę dawało „07:41 → 08:35, 55 min”.
- **Sprawdzone ręcznie:** Dworzec → Port Lotniczy na żywych danych (54 min przy 07:41 → 08:35, etykiety bez „najmniej przesiadek”
  przy równej liczbie przesiadek), 176/176 pojazdów z rodzajem z rozkładu, atrybucja OSM czytelna w trybie ciemnym, tytuł karty,
  zapis trasy bez zdublowanego podtytułu, pole „Linia” w formularzu reguły.

## 2026-11-14 (poranek) — porządki dokumentacji i bazy testowej

- **Co zrobiono:**
  - Usunięto 2 testowe trasy (`id=1`, `id=2`) pozostałe w `backend/data/app.sqlite` po audycie (`saved_route: 0`, `route_rule: 0`).
  - Zaktualizowano i skrócono sekcję `Stan prac` w `CLAUDE.md` (odzwierciedla wdrożony wygląd „Baltic Glass HUD” i poprawki z audytu 2026-11-14) oraz uaktualniono liczby testów w `README.md` (`949` backend / `178` frontend) i opis `.claude/launch.json`.
- **Weryfikacja:** `make check` zielony po edycjach; uruchomione lokalne serwery deweloperskie na portach `8000` i `5173`.

## 2026-11-14 (rano) — poprawka warstw i nieprzezroczystości podpowiedzi autouzupełniania

- **Przyczyna problemu:**
  1. Karta `.composer` używała `backdrop-filter: blur(14px)` bez `z-index`, przez co tworzyła izolowany kontekst warstwowania poniżej późniejszych sąsiadów z `backdrop-filter` (`.segmented` oraz `.button--ghost`, np. „Odśwież”), które malowały się na liście `.combobox__list`.
  2. Lista `.combobox__list` miała półprzezroczyste tło `var(--glass)` z rozmyciem, przez co tekst spod spodu prześwitywał przez pozycje podpowiedzi.
- **Co zmieniono (`frontend/src/index.css`):**
  - Dodano `z-index: 20` na `.composer` oraz `position: relative; z-index: 30` na `.field:is(:focus-within, :has(.combobox__list))`, aby aktywne pole (także „Skąd” nad „Dokąd” i przyciskiem zamiany oraz na `#/trasy/nowa`) zawsze nakładało się ponad sąsiednie kontrolki.
  - Zmieniono `.combobox__list` na nieprzezroczyste tło `var(--surface)` z ramką `1px solid var(--border)`, `overscroll-behavior: contain`, cienkim suwakiem (`scrollbar-width: thin`) oraz obsługą `@media (forced-colors: active)`; usunięto zbędny duplikat z `@supports not (backdrop-filter)`.
- **Weryfikacja:**
  - Sprawdzono w headless Chromium na żywych serwerach (`http://localhost:5173/`) dla desktopu 1280×800 (tryb jasny i ciemny, pola „Dokąd” i „Skąd”), widoku mobilnego 390×844 oraz `#/trasy/nowa` (w tym `elementsFromPoint` bez przebijania `.segmented` ani `Odśwież`).
  - Uruchomiono `make check` po finalnych zmianach.

## 2026-11-14 — zmiana nazwy na GoGdańsk i wdrożenie nowego logo

- **Co zrobiono:**
  - Wycięto górny sygnet (Dworzec Główny, tramwaj, autobus i tory) z dostarczonego logo i wygenerowano zasoby `frontend/src/assets/gogdansk-mark.webp` (168×133 px) oraz zaokrągloną ikonę karty `frontend/public/favicon.png` (64×64 px, zastępującą stare `favicon.svg`).
  - W `frontend/src/App.tsx` i `frontend/src/index.css` podmieniono znak marki w nagłówku na dekoracyjny `<img className="brand__mark" width={42} height={33} alt="" aria-hidden="true">` w białej zaokrąglonej plakietce obok dwukolorowego napisu **Go**`Gdańsk` (`--brand-go` i `--brand-city` dopasowane do trybu jasnego i ciemnego przez `@media (prefers-color-scheme: dark)` i `light-dark()`).
  - Zmieniono widoczną nazwę aplikacji z „Trasa Gdańsk” na „GoGdańsk” w `frontend/index.html`, `frontend/src/lib/router.ts` (`APP_NAME`), `backend/app/main.py` (`title="GoGdańsk API"`), `backend/app/__init__.py`, `README.md`, `CLAUDE.md` oraz zaktualizowano/rozszerzono asercje w `frontend/src/App.test.tsx` i `frontend/src/lib/lib.test.ts` (zachowując kompatybilność klucza `localStorage` i `User-Agent`).
- **Weryfikacja:**
  - Headless Chromium na `http://localhost:5173/` (desktop 1280×800 jasny i ciemny na `/` i `#/trasy`, mobile 390×844 bez zawijania nagłówka i przepełnienia w poziomie).
  - Uruchomiono `make check` po finalnych zmianach.

<!-- Następne wpisy dodawać poniżej w tym samym formacie. -->

## 2026-11-14 — przełącznik wersji wizualnych w nagłówku (GoGdańsk)

- **Co zrobiono:**
  - Dodano moduł `frontend/src/lib/designVariants.ts` z rejestrem `DESIGN_VARIANTS` (na starcie aktywna wersja bazowa `v1` — `V1 · Obecna`), synchronizacją atrybutu `html[data-design]` przed pierwszym renderem (`initDesignVariant`), obsługą parametru `?design=` oraz zapisem wyboru w `localStorage` (`gogdansk:design-variant`) przez hook `useDesignVariant`.
  - Dodano dostępny pasek przełączania wersji `frontend/src/components/DesignSwitcher.tsx` (`role="toolbar"`, `focusgroup="toolbar wrap"`, `aria-pressed`, fallback `ArrowLeft`/`ArrowRight`/`Home`/`End` z roving `tabindex`) oraz osadzono go w górnym nagłówku w `frontend/src/App.tsx`.
  - Utworzono dedykowany arkusz stylów wariantów `frontend/src/styles/variants.css` (importowany w `frontend/src/main.tsx`), stylujący pigułkę przełącznika w jasnym i ciemnym trybie oraz układ mobilny `< 760 px` pod głównym paskiem nagłówka bez kolizji z kontrolkami zoomu Leaflet.
  - Dodano testy zachowania w `frontend/src/components/DesignSwitcher.test.tsx` oraz rozszerzono `frontend/src/App.test.tsx`.
- **Weryfikacja:**
  - Headless Chromium na `http://localhost:5173/` (desktop 1280×800 jasny `/` i ciemny `#/trasy` oraz mobile 390×844 bez kolizji i bez przepełnienia poziomego).
  - Uruchomiono `make check` po finalnych zmianach.

## 2026-11-14 — 5 wariantów wizualnych UI (V1–V5) przy wspólnej logice GoGdańsk

- **Co zrobiono:**
  - Rozszerzono rejestr w `frontend/src/lib/designVariants.ts` do 6 wariantów (`Obecna` `baseline` oraz `V1 Editorial`–`V5 Acrylic`) z kontekstem `DesignVariantProvider` / `useCurrentDesignVariant` w `App.tsx` i stałym dokiem `<DesignSwitcher />` na stronie mapy.
  - Wydzielono wspólną logikę wyszukiwania połączeń, geolokalizacji, przystanków i pojazdów do `frontend/src/hooks/useMapPlanner.ts` oraz responsywności do `frontend/src/hooks/useMediaQuery.ts` (`useDesktopWide` na bazie `useSyncExternalStore`), zachowując 100% istniejących integracji API i stanu bez makiet.
  - Wydzielono komponenty pomocnicze `BrandBar.tsx` (`BrandMarkLink`, `MainNav`), `MapLegend.tsx` i `PlannerForm.tsx` (przycisk „Szukaj połączenia” z walidacją dla `V1`, zwijanie paska wyszukiwania i trasy alternatywne w `V2`, układ jednoczesny i zakładki mobilne w `V4`/`V5`).
  - Rozszerzono `MapView.tsx` (palety linii na wariant, przygaszone `secondarySegments` w `V2`, dynamiczny padding `fitBounds`, `map.invalidateSize()`), `mapGeometry.ts`, `VariantCard.tsx` (`wayfinding-diagram` w `V3`, chip opóźnienia i kierunek w podsumowaniu) oraz `NearbyStops.tsx` (siatka odjazdów i fallback „Moja lokalizacja” dla `V4`/`V5`).
  - Dodano 5 arkuszy stylów w `frontend/src/styles/` (`v1-editorial.css`, `v2-urban-glass.css`, `v3-wayfinding.css`, `v4-tactical-hud.css`, `v5-swiss-acrylic.css`) ładowanych z `frontend/src/main.tsx` wraz z `variants.css` (z jawnym `color-scheme: only light` / `only dark`, animacjami w `@media (prefers-reduced-motion: no-preference)` oraz obsługą desktop/mobile).
  - Rozszerzono testy zachowania w `App.test.tsx`, `DesignSwitcher.test.tsx`, `components.test.tsx` i `MapPage.test.tsx`.
- **Weryfikacja:**
  - Headless Chromium na `http://localhost:5173/` oraz backendzie `http://localhost:8000` dla wszystkich 6 wersji (desktop `1280×800` jasny/ciemny, `1024×768`, mobile `390×844`, wyszukiwanie połączeń z autouzupełnianiem, `#/trasy`), zero błędów konsoli i zero kolizji elementów.
  - Uruchomiono `make check` po finalnych zmianach.

## 2026-11-14 — nowe warianty wizualne V6 Jasny, V7 Zielony i V8 Grafit (bez usuwania dotychczasowych)

- **Co zrobiono:**
  - Zachowano w 100% dotychczasowe wersje (`Obecna`, `V1`–`V5`) i dodano 3 nowe przełączniki w `frontend/src/lib/designVariants.ts`: `V6 Jasny` (`v6` — dopracowany jasny styl gdański), `V7 Zielony` (`v7` — kontrastowy wariant z zielonym nagłówkiem i kartą trasy) oraz `V8 Grafit` (`v8` — grafitowy nagłówek z pomarańczowym akcentem i proporcjonalnym paskiem etapów).
  - Wprowadzono wspólne usprawnienia ergonomii dla `V6`–`V8` w `frontend/src/styles/variants.css` i `PlaceField.tsx`: zwarty dwuwierszowy komponent „Skąd → Dokąd” bez pudełek w pudełkach (podpowiedź przeniesiona do `placeholder` przy zachowaniu `aria-describedby`, przycisk zamiany na linii podziału), kompaktowy jednowierszowy nagłówek „Przystanki w pobliżu” oraz czytelny układ odjazdów bez przycinania nazw kierunków i bez ciężkich ramek wokół statusu `na żywo`.
  - W `VariantCard.tsx` i `MapView.tsx` dodano kroki piesze z ikoną i czasem w podsumowaniu wariantu (`V6`–`V8`), proporcjonalny pasek etapów podróży `.fusion-bar` (`V7`, `V8`), stonowane filtry kafelków mapy w trybie jasnym i ciemnym (`color-scheme: light dark` z `light-dark()` i fallbackiem `@media (prefers-color-scheme: dark)`) oraz przygaszone trasy alternatywne na mapie.
  - Dodano arkusze stylów dla wariantów `v6`, `v7` i `v8` (w tym `grafit.css`) oraz rozszerzono testy w `DesignSwitcher.test.tsx`, `App.test.tsx`, `components.test.tsx` i `MapPage.test.tsx`.
- **Weryfikacja:**
  - Sprawdzono w headless Chromium na `http://localhost:5173/` dla `v6`, `v7`, `v8` w rozdzielczościach `1280×800` i `390×844`.
  - Uruchomiono `make check` po zmianach.

## 2026-11-14 — dopracowanie stylu V7 Zielony: rebranding logo, wspólny interfejs „Moje trasy”, dokowana legenda i ergonomia pól

- **Co zrobiono:**
  - **Rebranding logo GoGdańsk**: zaprojektowano od podstaw kontrastowy, wektorowy sygnet `frontend/src/assets/gogdansk-logo.svg` oraz `frontend/public/favicon.svg` (sylwetka nowoczesnego pojazdu szynowego z panoramiczną szybą, złotą koroną gdańską/pantografem i dynamicznymi szynami nawigacyjnymi) oraz zaktualizowano `BrandBar.tsx` i style `.brand` (kapsuła `[GO]` + wyrazisty napis `Gdańsk` + podtytuł `ZTM · Trasy na żywo` z `aria-hidden="true"` dla zachowania dostępnej nazwy linku).
  - **Wspólny interfejs „Mapa” ↔ „Moje trasy” bez przeładowania strony**: w `App.tsx`, `MapPage.tsx`, `RouteDetailPage.tsx` i `RouteEditorPage.tsx` zintegrowano widoki `#/trasy`, `#/trasy/nowa`, `#/trasy/:id` oraz `#/trasy/:id/edytuj` wewnątrz pływającego panelu planera nad tą samą, nieodmontowywaną mapą (`app--map`), z podglądem wybranej zapisanej trasy i jej wariantów bezpośrednio na mapie.
  - **Przeniesienie paska legendy (`Autobus · Tramwaj · Pieszo · na żywo`)**: usunięto pływający nad mapą pasek `.map-hud` (zasłaniający przebieg trasy) i zadokowano go jako dolny pasek statusu wewnątrz panelu planera (`.map-hud--panel`).
  - **Odstępy w polach formularza i korekta chipa opóźnienia**: dodano wygodny wewnętrzny padding (`6px 12px`, `min-block-size: 38px`) i obramowanie pól tekstowych w `.composer` (`V6`–`V8`), rozdzielono `placeholder` od `hint` w `PlaceField.tsx` / `PlannerForm.tsx` oraz ukryto w `VariantCard.tsx` chip `+0 min`, gdy opóźnienie po zaokrągleniu do minut wynosi `0`.
- **Weryfikacja:**
  - Sprawdzono wizualnie w headless Chromium (`1280×820` i `390×844`) na `#/`, `#/trasy` i `#/trasy/nowa` w stylu `V7 Zielony`.
  - Rozszerzono testy w `App.test.tsx` i `components.test.tsx` oraz uruchomiono `make check`.

## 2026-11-14 — pozostawienie wyłącznie stylów Zielony, Jasny i Grafit

- **Co zrobiono:**
  - Usunięto starsze wersje wizualne (`Obecna`/`baseline` oraz `V1`–`V5`: `v1-editorial.css`, `v2-urban-glass.css`, `v3-wayfinding.css`, `v4-tactical-hud.css`, `v5-swiss-acrylic.css`, `gogdansk-mark.webp`, `useMediaQuery.ts`) i uproszczono ścieżki warunkowe w `App.tsx`, `MapPage.tsx`, `VariantCard.tsx`, `MapView.tsx`, `PlannerForm.tsx` oraz `useMapPlanner.ts`.
  - W `frontend/src/lib/designVariants.ts` pozostawiono wyłącznie 3 style: `Zielony` (`v7` — domyślny), `Jasny` (`v6`) oraz `Grafit` (`v8`), z walidacją i fallbackiem do `v7` dla nieznanych lub usuniętych identyfikatorów z `localStorage`.
  - Zaktualizowano testy w `DesignSwitcher.test.tsx`, `App.test.tsx`, `components.test.tsx` oraz `MapPage.test.tsx`.
- **Weryfikacja:**
  - Uruchomiono `make format && make check` oraz zweryfikowano przełącznik w przeglądarce.

## 2026-11-14 — synchronizacja pojazdów na mapie po włączeniu zapisanej trasy z „Moje trasy”

- **Co zrobiono:**
  - W `useMapPlanner.ts` i `MapPage.tsx` powiązano filtrowanie linii dla `useVehicles` z aktywnym wariantem podglądanej trasy z „Moje trasy” (`previewVariant` z `RouteDetailPage`), automatycznym wyłączaniem `showAll` po otwarciu/wyborze wariantu trasy oraz obsługą tras alternatywnych (`secondaryVariants`) w podglądzie zapisanej trasy.
  - W `useMapData.ts` (`useVehicles`) dodano natychmiastowe czyszczenie poprzednich pozycji pojazdów przy zmianie zestawu linii (`key`) lub trybu pobierania (`useBounds`), aby pojazdy z wcześniejszego wyszukiwania nie zostawały na mapie.
  - Rozszerzono testy zachowania w `MapPage.test.tsx` i `App.test.tsx`.
- **Weryfikacja:**
  - Uruchomiono `make format && make check`.

## 2026-11-14 — punkt pośredni „Przez” (A → C → B) w planerze i w „Moje trasy”

- **Co zrobiono:**
  - **Backend**:
    - Rozszerzono model `SavedRoute` (`backend/app/models/saved_route.py`) o opcjonalne kolumny `via_label`, `via_lat`, `via_lon` (z automatycznym `ALTER TABLE` przy starcie dla istniejącej bazy SQLite w `backend/app/database.py`) oraz schematy `RouteIn` / `RouteOut` (`backend/app/schemas/api.py`) o `via: PlaceIn | None = None` wraz z walidacją `origin != via` i `destination != via`.
    - W `backend/app/services/journey_search.py` rozszerzono `search_variants` oraz `_search_window` o dwuetapowe wyszukiwanie z punktem pośrednim `via` (`A → C` i natychmiast dalej `C → B` z zachowaniem bufora przesiadkowego `DEFAULT_TRANSFER_BUFFER_S = 120` s oraz czasu dojścia pieszego w punkcie `C`), scalanie odcinków w `_combine_via` oraz filtrowanie Pareto połączonych wariantów.
    - W `backend/app/services/journey_service.py`, `backend/app/api/journeys.py` i `backend/app/api/routes.py` dodano obsługę parametrów `via_lat` i `via_lon` w `GET /api/v1/journeys` (z kodami błędów `incomplete_via` oraz `no_stops_near_via`) i przekazywanie punktu `via` dla zapisanych tras w `GET /api/v1/routes/{id}/journeys`.
  - **Frontend**:
    - Rozszerzono `Place` / `SavedRoute` / `RouteInput` (`frontend/src/api/types.ts`, `frontend/src/api/client.ts`), `placesText` (`Dom → Przez → Praca` w `frontend/src/lib/routeText.ts`) oraz `validateRoute` (`frontend/src/lib/validation.ts`).
    - W `PlannerForm.tsx`, `useMapPlanner.ts` i `RouteEditorPage.tsx` dodano przycisk `+ Dodaj punkt pośredni`, rozwijane pole autouzupełniania `Przez` z przyciskiem `Usuń punkt pośredni`, znacznik pośredni `.composer__dot--via` oraz zapisywanie trasy z punktem pośrednim.
    - W `MapView.tsx`, `MapPage.tsx` i `RouteDetailPage.tsx` dodano pinezkę pośrednią `C` (`.map-pin--via`) na mapie oraz uwzględnienie punktu pośredniego przy dopasowywaniu widoku mapy (`fitBounds`).
  - **Testy**:
    - Dodano testy jednostkowe i integracyjne w `backend/tests/test_journey_search.py`, `backend/tests/test_api.py`, `frontend/src/lib/lib.test.ts`, `frontend/src/components/MapView.test.tsx`, `frontend/src/pages/MapPage.test.tsx` oraz `frontend/src/pages/pages.test.tsx`.
- **Weryfikacja:**
  - Uruchomiono `make format && make check` oraz zweryfikowano widok w headless Chromium.

## 2026-11-14 — nowe logo GoGdańsk (emblemat Dworca Gdańsk Główny i tramwaju z koroną)

- **Co zrobiono:**
  - Wycięto dostarczoną ilustrację z Dworcem Gdańsk Główny, wieżą zegarową i tramwajem w koronie z przezroczystym tłem (subpikselowe wygładzanie okrągłej ramki oraz de-matting iglicy wieży zegarowej bez białej obwódki, z uzupełnieniem dolnej krawędzi okręgu) i wygenerowano zasoby `frontend/src/assets/gogdansk-logo.webp` (`256×256`) oraz `frontend/public/favicon.png` (`128×128`).
  - Zaktualizowano `BrandBar.tsx`, `frontend/index.html` oraz style `.brand__mark` w `index.css` i arkuszach wariantów (`v6`, `v7`, `grafit.css`) (`48×48 px`, `filter: drop-shadow(...)`, bez prostokątnego obramowania przycinającego iglicę wieży).
- **Weryfikacja:**
  - Zweryfikowano wygląd nagłówka w headless Chromium dla stylów `Zielony`, `Jasny` i `Grafit` oraz uruchomiono `make format && make check`.

## 2026-11-14 — review zmian z nieobecności, neutralne nazwy stylów, naprawa „Przez” blisko startu/celu

- **Co zrobiono:**
  - Review raportu z 14.11: `make check` zielony, wykryto błąd w „Przez” (oba etapy wymagały przejazdu, więc C blisko A lub B dawało pusty wynik) oraz braki w dokumentacji.
  - Style przemianowano na neutralne: `v7` Zielony, `v6` Jasny, `v8` Grafit (`frontend/src/lib/designVariants.ts` i testy); pliki CSS bez zmian.
  - Naprawa w `backend/app/services/journey_search.py`: `_walk_from_start` i `_walk_to_end` dodają warianty z dojściem pieszo do C lub od C (limit `VIA_WALK_MAX_S` = 20 min). Trzy nowe testy (`test_via_next_to_*`, `test_via_far_from_both_ends_*`), czerwone przed poprawką.
  - Dokumentacja: README (parametry `via_*`, błędy, ograniczenia, liczby testów), `docs/adr/0006-punkt-posredni.md`, `CLAUDE.md`.
- **Decyzja i powód:** osobne przypadki zamiast zmiany RAPTOR, bo algorytm musi zostać opisany tak, jak jest („podstawowy RAPTOR”). Nazwy stylów zmienione, bo nazwy cudzych produktów w UI nie mają uzasadnienia.
- **Weryfikacja:** `make check` zielony (backend 955 testów, 99,6%; frontend 193). Nie sprawdzano wydajności „Przez” na pełnym rozkładzie ani w przeglądarce.

## 2026-11-14 — asystent głosowy AI (Gemini): agent z narzędziami planera

- **Co zrobiono:**
  - Backend: neutralny interfejs `app/clients/llm.py`, klient `app/clients/gemini.py` (REST `generateContent`, wywoływanie funkcji, nagranie jako `inlineData`, klucz w nagłówku), pętla agenta `app/services/assistant.py` (narzędzia `search_places`, `plan_trip`, końcowe `propose_trips` / `ask_user`, limit 6 kroków), endpointy `GET/POST /api/v1/assistant`, konfiguracja `GEMINI_API_KEY`, `GEMINI_MODEL`, `ASSISTANT_DEMO_URL` (klucz z `repr=False`). Wspólne wyszukiwanie miejsc wydzielone do `app/services/place_search.py`.
  - Frontend: `VoiceAssistant.tsx` (mikrofon z `aria-pressed`, pole tekstowe, „Usłyszałem: …”, propozycje i pytania), `useVoiceRecorder.ts` (MediaRecorder, limit 15 s), `lib/wav.ts` (WAV 16 kHz mono w przeglądarce), podpięcie w `MapPage.tsx` (wybór propozycji wypełnia Skąd/Przez/Dokąd).
  - Dokumentacja: `docs/adr/0007-asystent-glosowy.md`, README (funkcja, konfiguracja klucza, API, ograniczenia i prywatność), `backend/.env.example`.
- **Decyzja i powód:** agent z narzędziami zamiast parsera reguł, bo wypowiedzi typu „spod galerii nad morze” wymagają rozumienia i porównania kandydatów. Model nie podaje współrzędnych ani godzin (identyfikatory miejsc, czasy z planera), żeby nie mógł ich zmyślić. Gemini z nagraniem bezpośrednio (decyzja Jana), WAV, bo to format pewnie przyjmowany.
- **Weryfikacja:** `make check` zielony (backend 969 testów, 99,6%; frontend 204). Testy z fałszywym modelem: przebieg z narzędziami, zmyślony identyfikator, nieznane narzędzie i limit kroków, brak klucza, awaria usługi, kształt zapytania do Gemini (klucz poza adresem). W przeglądarce: bez klucza przycisk pokazuje instrukcję, widok mobilny bez przewijania w poziomie. Nie sprawdzono z prawdziwym kluczem Gemini.

## 2026-11-14 — asystent głosowy: uruchomienie na żywo przez Vertex AI

- **Co zrobiono:**
  - Próba z kluczem AI Studio zakończyła się HTTP 402 (osobna przedpłata, kredyty z wersji próbnej się nie liczą). Zwykły klucz API nie działa z Vertex AI (HTTP 401), a klucz powiązany z kontem usługi blokowała zasada organizacji `iam.managed.disableServiceAccountApiKeyCreation`.
  - Konfiguracja Google Cloud (na zgodę właściciela): rola `roles/orgpolicy.policyAdmin` na poziomie organizacji, włączone Organization Policy API w projekcie, wyjątek `allowedServices` tylko dla projektu. Utworzony i usunięty tymczasowy klucz; `gcloud` zainstalowany z AUR.
  - Kod: `app/clients/gemini.py` (`gcloud_token_provider`, nagłówek `Authorization: Bearer` zamiast klucza), `app/config.py` (`GEMINI_AUTH`, `GEMINI_BACKEND`, `GOOGLE_CLOUD_PROJECT`, `VERTEX_LOCATION`), `app/main.py` (`_gemini`). Trzy nowe testy.
- **Decyzja i powód:** token z `gcloud` w Vertex AI, bo jedynie ta ścieżka działa z kredytami wersji próbnej i z zasadami organizacji. Klucz nie jest już potrzebny (usunięty z `backend/.env` i z Google Cloud).
- **Weryfikacja:** pierwsza próba na żywo: 3 propozycje plaż z czasami z planera (Jelitkowo 25 min, linia 227), ~18 s. W przeglądarce: pytanie → „Usłyszałem…” → propozycje → wybór wypełnia Skąd/Dokąd i rysuje trasę. Nie sprawdzono nagrywania głosu z mikrofonem (podgląd go nie ma).

## 2026-11-14 — asystent na VPS: logowanie kluczem konta usługi (bez gcloud)

- **Co zrobiono:** dodano tryb `GEMINI_AUTH=service_account` (`backend/app/clients/service_account.py`): asercja JWT RS256 podpisana przez `openssl`, wymiana na token dostępu, odnawianie 5 min przed wygaśnięciem; konfiguracja `GOOGLE_APPLICATION_CREDENTIALS`. Konto usługi `gogdansk-asystent` dostało rolę `roles/aiplatform.user` w projekcie.
- **Decyzja i powód:** tryb `gcloud` nie zadziała na VPS (brak `gcloud` i zalogowanego użytkownika), a asystent ma działać na serwerze, nie tylko lokalnie. Klucz konta usługi + `openssl` zamiast biblioteki `google-auth`, żeby nie dodawać zależności.
- **Weryfikacja:** 10 nowych testów (backend 982): asercja, **prawdziwy podpis RSA zweryfikowany przez `openssl`**, odnawianie tokenu, błędy bez wycieku sekretów, konfiguracja. Nie sprawdzono jeszcze na żywo z prawdziwym kluczem ani na VPS.
- **Dalsze kroki (zrobione):** organizacja blokowała klucze kont usług (`iam.disableServiceAccountKeyCreation`), więc wyłączono tę zasadę tylko dla jednego projektu (`gcloud org-policies set-policy`, `enforce: false`); po kilku minutach propagacji użytkownik sam utworzył klucz (plik poza repozytorium, 0600).
- **Weryfikacja na żywo (tryb `service_account`, bez gcloud):** „z Dworca Głównego do Brzeźna przez Wrzeszcz” → propozycja z przesiadką we Wrzeszczu (linie 2 i 5, 42 min), ~15 s.
- **Otwarte:** wdrożenie na VPS (na polecenie użytkownika); po pokazie usunąć klucz konta usługi.

## 2026-11-14 — audyt prac nad asystentem głosowym i punktem pośrednim „Przez” (bez zmian w kodzie)

- **Co zrobiono:** zweryfikowano raport `RAPORT_PRACY_2026-11-14_asystent.md` wraz z kodem backendu i frontendu (w tym dodanym później `service_account.py`) oraz zmierzono wydajność wyszukiwania „Przez” na pełnym lokalnym `timetable.sqlite`. Zapisano raport i plan poprawek w `AUDYT_2026-11-14_asystent.md`.
- **Decyzja i powód:** zgodnie z poleceniem użytkownika kod aplikacji nie był jeszcze zmieniany — zebrano konkretne błędy brzegowe i rozjazdy (walidacja `via == origin/destination` i przekazywanie `depart_in_minutes` w `Toolbox`, wyścig `getUserMedia` w `useVoiceRecorder`, czyszczenie pola „Przez” i etykieta `"Moja lokalizacja"` vs `"Twoja lokalizacja"`, brak testu `VoiceAssistant` w `MapPage.test.tsx`, nieaktualne liczby w `README.md`/`CLAUDE.md`) w jednym raporcie do wdrożenia.
- **Weryfikacja:** `make check` zielony (backend 982 testy, 99,65%; frontend 204 testy, 97,75% linii; build JS/CSS OK); na `timetable.sqlite` 60 losowych zapytań `via` dało 0 naruszeń (p50 = 457,2 ms, max = 712,9 ms; przypadki brzegowe z dojściem blisko startu / nocnym oknem do ~1,7–2,4 s).

## 2026-11-14 — asystent głosowy jako ikona przy nawigacji i modalne okno czatu

- **Co zrobiono:**
  - `MapPage.tsx`: usunięto sekcję asystenta spod formularza trasy w `.planner__scroll` i przeniesiono ją do nagłówka panelu (`.site-header--embedded.panel-header`) obok `<MainNav />` („Mapa | Moje trasy”), lecz poza samym boksem `<nav>`; dodano klasę `.planner--dimmed`, gdy okno czatu jest otwarte, oraz powrót na `#/` po wyborze trasy z widoku „Moje trasy”.
  - `VoiceAssistant.tsx` + `useVoiceRecorder.ts`: zamieniono widok początkowy na samą ikonę mikrofonu (`.voice-trigger`), po kliknięciu otwierającą natywny `<dialog className="voice-dialog">` (`showModal()`, `closedby="any"` z fallbackiem pointerdown/click na tło, przycisk zamknięcia) z tytułem „Powiedz, skąd i dokąd chcesz dotrzeć”. Dodano miganie całego okna czatu w trakcie nagrywania (`voice-dialog--recording`), widok szukania (`voice-dialog--searching`) z mrugającym logo `gogdansk-logo.webp` oraz napisem „GoGdańsk szuka dla Ciebie najlepszej trasy” / „Proszę czekać…” i przyciskiem „Anuluj szukanie”, a także `cancel()` w `useVoiceRecorder`, żeby zamknięcie modalu podczas nagrania nie wysyłało dźwięku do API.
  - CSS (`index.css`, `variants.css` oraz arkusze wariantów `v6`/`v7`/`grafit.css`): jednowierszowy nagłówek w wariantach Zielony/Jasny/Grafit na desktopie (392–396 px) i mobile (390 px), przyciemnienie planera z poświatą (`::backdrop` + `.planner--dimmed`), animacje pod `@media (prefers-reduced-motion: no-preference)` (< 1,1 Hz, zgodne z WCAG 2.3.1).
- **Decyzja i powód:** natywny `<dialog>` otwierany przez `showModal()` zamiast ręcznego overlayu — warstwa górna (top-layer), natywne `Esc` i blokada przewijania tła (`overscroll-behavior: contain`) bez duplikowania trapów fokusu; zachowano możliwość pisania i anulowania w okienku dla przeglądarek bez mikrofonu i dostępności (WCAG 2.2.2).
- **Weryfikacja:** testy komponentowe i integracyjne w `VoiceAssistant.test.tsx` oraz `MapPage.test.tsx` (15 plików, 206 testów frontendowych), inspekcja zrzutów ekranu w headless Chromium (v7/v6/v8, jasny i ciemny motyw, mobile 390×844, stan otwarcia, nagrywania i szukania) oraz `make check`.

## 2026-11-14 — poprawki asystenta z audytu (`AUDYT_2026-11-14_asystent.md`) i limit zapytań

- **Co zrobiono (backend):** `Toolbox.plan` odrzuca punkt pośredni równy startowi lub celowi i nie traktuje `True` jako minut (A1); `propose_trips` przyjmuje `depart_in_minutes`, a odpowiedź niesie je w propozycji (A2); etykieta „Moja lokalizacja” jak w interfejsie (B2); komunikat o wyłączeniu opisuje wszystkie tryby (D1); **limit zapytań** do `/assistant` (`app/services/rate_limit.py`, `ASSISTANT_RATE_PER_MINUTE`, `ASSISTANT_DAILY_LIMIT`, `429 rate_limited`), bo na VPS każde zapytanie kosztuje kredyty.
- **Co zrobiono (frontend, po przebudowie designu przez drugiego agenta):** `useVoiceRecorder` — numer sesji i blokada drugiego startu: zamknięcie okna w trakcie prośby o zgodę zwalnia mikrofon i nie pokazuje błędu, pusty zapis daje komunikat (A3); klucz listy propozycji (B3); komunikat D1; wybór propozycji ustawia godzinę planera i remontuje formularz, więc znika też niezatwierdzony tekst w „Przez” (B1, A2); testy integracyjne w `MapPage.test.tsx` (C1).
- **Decyzja i powód:** B1 najpierw próbowałem naprawić w `PlaceField` (czyszczenie po zmianie `value`), ale test pokazał, że nie dotyczy to tekstu wpisanego bez wyboru; prostszy i pewniejszy jest remount formularza (`key`). B4 (kreska piesza przez C) odłożone.
- **Weryfikacja:** backend 989 testów, frontend 212 testów. Nie sprawdzono limitu pod rzeczywistym obciążeniem ani za reverse proxy (adres klienta bez `X-Client-Id` to adres proxy).

## 2026-11-14 — nakładka asystenta wyłącznie w panelu planera oraz styl „Grafit” jako jedyny motyw

- **Co zrobiono:**
  - `frontend/src/hooks/useVoiceAssistant.ts`, `frontend/src/components/VoiceAssistant.tsx`, `frontend/src/pages/MapPage.tsx`: usunięto pełnoekranowy `<dialog>` oraz przyciemnienie mapy. Cała procedura asystenta odbywa się teraz w obrębie lewego panelu planera wewnątrz `.planner__stage`: treść pod nagłówkiem (`.planner__body`) dostaje przyciemnienie i rozmycie oraz atrybut `inert`, a mapa obok pozostaje w pełni odkryta i interaktywna. Nakładka `<VoicePanel />` wyświetla nagłówek „Powiedz, skąd i dokąd chcesz jechać” oraz okrągły przycisk mikrofonu wzorowany na ikonie w nagłówku (`.voice__mic`) z dwoma koncentrycznymi pierścieniami (`.voice__wave-ring`) falującymi wokół przycisku w trakcie nagrywania (`@media (prefers-reduced-motion: no-preference)`), a także stan szukania z mrugającym logo GoGdańsk, polem tekstowym i obsługą `Esc` z przywróceniem fokusu na `.voice-trigger`.
  - Uproszczenie stylów do pojedynczego motywu **„Grafit” (`v8`)**: usunięto moduł przełącznika wariantów (`designVariants.ts`, `DesignSwitcher.tsx`, `DesignSwitcher.test.tsx` i arkusze pozostałych stylów), `DesignVariantProvider` i `.design-dock` w `App.tsx`, `index.html`, `main.tsx`, `MapView.tsx`, `VariantCard.tsx` oraz selektory `v6`/`v7` z `variants.css` i `grafit.css`.
  - CSS (`index.css`, `grafit.css`, `variants.css`): style `.planner__stage`, `.planner__body`, `.voice-overlay`, animacja `@keyframes voice-wave-ripple` i podniesienie dolnego panelu `.planner--voice` na wąskim ekranie tak, aby górna część mapy była widoczna.
  - Przemianowano arkusz motywu Grafit na `frontend/src/styles/grafit.css` (z aktualizacją importu w `frontend/src/main.tsx`) i ujednolicono nazewnictwo stylu w dokumentacji prac.
  - Testy (`VoiceAssistant.test.tsx`, `MapPage.test.tsx`, `App.test.tsx`, `components.test.tsx`): pokrycie nakładki w obrębie panelu, `inert` na `.planner__body`, zachowania fokusu przy otwieraniu i `Esc`, pierścieni `.voice__wave-ring` oraz pojedynczego motywu Grafit.
- **Decyzja i powód:** natywny `<dialog>` z `::backdrop` zasłaniał cały widok z mapą; osadzenie nakładki wyłącznie w `.planner__stage` z atrybutem `inert` na zakrytej treści `.planner__body` i powrotem fokusu na `.voice-trigger` pozwala zachować pełny podgląd mapy przy zachowaniu dostępności klawiaturowej i czytnikowej; pozostawienie tylko stylu „Grafit” uprościło kod i usunęło pływający pasek przełączania wersji.
- **Weryfikacja:** inspekcja wizualna w headless Chromium (1280×800 jasny/ciemny motyw oraz 390×844 mobile: panel zamknięty, nakładka otwarta, nagrywanie z falującą otoczką, szukanie z logo GoGdańsk), `make format` oraz `make check` (backend 989 testów, 99,66% pokrycia; frontend 14 plików / 205 testów, 98,08% linii; oxlint 0 ostrzeżeń i 0 błędów; build Vite OK).


## 2026-11-14 — prototyp dojścia po ulicach i ADR 0008

- **Co zrobiono:** prototyp (poza aplikacją, `docs/prototypy/dojscie-kod/`): graf pieszy z OSM (Overpass, ~41 MB, centrum Gdańska), profil zachowawczy, przyklejanie do ulic, ograniczony Dijkstra. Porównanie z linią prostą na 1 753 parach przystanków z tabeli `footpaths` oraz test podwórek na 376 budynkach w głębi osiedli i 150 przy ulicach. Mapy do oceny: `docs/prototypy/dojscie-po-ulicach.html`, `docs/prototypy/podworka.html`. ADR 0008 z planem wdrożenia.
- **Wyniki:** mediana drogi po ulicach 1,39× linii prostej (model 1,25×), 24% par o ponad połowę dłuższe niż w modelu, 0 tras krótszych niż linia prosta, 3 ms na Dijkstra. Zakaz ścieżek wewnątrz kwartału obcina dojście do przystanku z 85% do 57%; kara ×2 zostawia 84% i zmniejsza trasy z ponad 50 m cudzych ścieżek z 23% do 10%.
- **Decyzja i powód:** własny graf (bez usług zewnętrznych i bibliotek, z odwrotem do linii prostej) z karą zamiast zakazu. Zakaz niszczy dostępność osiedli, a publiczne usługi routingu wysyłałyby lokalizację użytkownika na zewnątrz.
- **Do sprawdzenia przy wdrożeniu:** naiwny graf w listach Pythona zajmuje ok. 324 MB (po serializacji 12 MB), więc plan zakłada zwarty format tablic i próg poniżej 80 MB; trasy przez prywatne podwórka mogą się zdarzać, bo OSM nie zna statusu własności.

## 2026-11-14 — ujednolicenie koloru linii autobusowych w motywie „Grafit” (stalowy granat)

- **Co zrobiono:**
  - `frontend/src/styles/grafit.css`: zmieniono tokeny autobusowe ze zbyt jaskrawego cyjanowego błękitu (`#0284c7` / `#38bdf8`) na spójny z paletą **stalowy granat** (`--v8-bus-light: #25527a` w dzień — kontrast `8,18:1` z białym numerem; `--v8-bus-dark: #3576ad` w nocy — kontrast `4,83:1` z białym numerem i `3,46:1` z ciemnym tłem kart) oraz zsynchronizowano tło znacznika pojazdu na mapie `.map-vehicle--bus` (`linear-gradient(135deg, #1b3d5c 0%, var(--bus) 100%)`).
  - `frontend/src/components/MapView.tsx`: ujednolicono kolor odcinków autobusowych na mapie (`ROUTE_COLORS.bus: '#25527a'` oraz akcent przepływu `'#bfdbfe'`).
  - `frontend/src/components/MapView.test.tsx`: rozszerzono test rysowania segmentów trasy o asercje sprawdzające kolory `stroke` na warstwach `.route-core--bus` (`#25527a`) i `.route-flow--bus` (`#bfdbfe`).
- **Weryfikacja:**
  - Porównano oba warianty (stalowy granat `#25527a` vs łupkowy grafit `#334155`) oraz zweryfikowano wdrożony stalowy granat w headless Chromium (`1280×820`, motyw jasny i ciemny) na trasie autobus `175` + tramwaj `3`.
  - Uruchomiono `make format && make check`.
- Przebudowano UI/UX nakładki asystenta głosowego i tekstowego („Powiedz, skąd i dokąd chcesz jechać”):
  - Zastąpiono wyblakłe tło nakładki ciemnym granatem/grafitem z rozmyciem (`rgb(2 6 23 / 0.9)` + `backdrop-filter: blur(12px)` w `frontend/src/index.css`) spójnym z górnym paskiem, wygaszając przycisk mikrofonu w nagłówku (`.voice-trigger[aria-expanded='true']:not(:focus-visible)`) przy zachowaniu dostępności i powrotu fokusu.
  - Wyrównano wyśrodkowany nagłówek (`17px` / `1.0625rem`) i obramowany przycisk `×` w jednej linii (`items-center`), zmieniono główne CTA mikrofonu na pomarańczowy akcent z falującym pierścieniem nasłuchiwania, skrócono placeholder do `"Np. z Wrzeszcza na Jelitkowo..."`, podłączono aktywny pomarańczowy stan przycisku „Zapytaj” po wpisaniu tekstu, dodano dekoracyjną ikonę kłódki w informacji o prywatności oraz 3 klikalne podpowiedzi przykładowych zapytań uruchamiane wspólnym helperem `submitText` w `frontend/src/hooks/useVoiceAssistant.ts`.
  - Dopisano testy zachowania w `frontend/src/components/VoiceAssistant.test.tsx`, zweryfikowano widok mobilny (`360×780`) i desktopowy (`1280×820`) w headless Chromium oraz uruchomiono `make format && make check`.
- Przebudowano okno asystenta głosowego i tekstowego do pełnoekranowego modala w stylu Dark Glassmorphism:
  - Przeniesiono `VoicePanel` w `frontend/src/components/VoiceAssistant.tsx` na natywny modalny `<dialog>` (`showModal()` w `Top Layer`, `closedby="any"` z fallbackiem pointerowym dla przeglądarek bez obsługi `closedby`, wyciszony `::backdrop` `rgb(11 15 25 / 0.8)` + `blur(40px)` oraz blokada łańcucha scrolla `overscroll-behavior: contain` w `frontend/src/index.css`) zakrywający mapę i pasek nagłówka na mobile oraz centrujący kartę `max-inline-size: 28rem` na desktopie; uproszczono `frontend/src/pages/MapPage.tsx` (bez osobnego `.planner--dimmed` / `inert`).
  - Wyrównano spójny pionowy rytm (bez odpychania podpowiedzi na sam dół), dodano okrągły szklany przycisk zamknięcia `×`, dwa koncentryczne pierścienie i poświatę radialną wokół gradientowego przycisku mikrofonu (pomarańczowy spoczynek -> czerwony gradient z ikoną stopu `StopIcon`, animowanym falowaniem i napisem `"Nagrywam... Kliknij ponownie, aby zakończyć"` po 1. kliknięciu), zintegrowany pasek wyszukiwania (input + `"Zapytaj"` w jednej szklanej kapsułce z `:has(:focus-visible)`), wyśrodkowaną informację o prywatności oraz lekkie chipy podpowiedzi z ikoną `SparkleIcon`.
  - Zaktualizowano i dopisano testy zachowania w `frontend/src/components/VoiceAssistant.test.tsx` oraz `frontend/src/pages/MapPage.test.tsx` (w tym natywne otwarcie `showModal` i light-dismiss), zweryfikowano widoki `360×780` (spoczynek, wpis, nagrywanie) i `1280×820` w headless Chromium oraz uruchomiono `make format && make check`.
- Przywrócono widok asystenta Dark Glassmorphism wyłącznie do wnętrza okna planera, usunięto odcięcie poświaty mikrofonu i skorygowano pionowe/dolne odstępy podczas nagrywania:
  - `frontend/src/pages/MapPage.tsx`, `frontend/src/components/VoiceAssistant.tsx`, `frontend/src/hooks/useVoiceAssistant.ts`: zmieniono `VoicePanel` z pełnoekranowego `<dialog>` na lokalną nakładkę `<section>` wewnątrz `.planner__stage`, przywracając `planner--dimmed planner--voice` oraz `inert` wyłącznie na `.planner__body` (mapa i nawigacja pozostają widoczne i interaktywne), a także bezwarunkową obsługę `Escape` w `useVoiceAssistant`.
  - `frontend/src/index.css`, `frontend/src/components/VoiceAssistant.tsx`: przeniesiono klasę `.scroller` z `.voice-overlay__body` na `.voice-overlay` i zastąpiono `filter: blur(28px)` na `.voice__halo` wygaszającym się `radial-gradient(...)`, eliminując przycięcie górnej krawędzi poświaty; usunięto `margin: auto` z `.voice-overlay__inner` (podnosząc treść pod górną pomarańczową linię bez pustej przerwy) oraz zwiększono oddech nad/pod kapsułką statusu `.voice-overlay__status` w trybie nagrywania (`360×780` i `1280×820`).
  - Zaktualizowano testy w `frontend/src/components/VoiceAssistant.test.tsx` i `frontend/src/pages/MapPage.test.tsx`, zweryfikowano zrzuty ekranu `360×780` i `1280×820` (spoczynek, wpis, nagrywanie) w headless Chromium oraz uruchomiono `make format && make check`.
- Odświeżono wyłącznie aktywny stan nagrywania asystenta głosowego (`recording === true`):
  - `frontend/src/components/VoiceAssistant.tsx`, `frontend/src/index.css`: zastąpiono małą ikonę stopu animowanym equalizerem 5 pionowych białych słupków (`RecordingEqualizer` animowany wyłącznie przez `transform: scaleY(...)` w `@media (prefers-reduced-motion: no-preference)`) na gradiencie `from-rose-500 to-red-600` (`#f43f5e -> #dc2626`) z różową poświatą i subtelniejszym falowaniem pierścieni, a czerwony alert statusu pod przyciskiem zmieniono w kompaktową szklaną pigułkę (`bg-white/[0.06]`, `border-white/10`) ze świecącą kropką REC, licznikiem czasu `tabular-nums` (`RecordingStatus` / `formatElapsed`) i zwięzłym tekstem `"Nagrywam... Kliknij, aby zakończyć"`.
  - Zaktualizowano i rozszerzono testy w `frontend/src/components/VoiceAssistant.test.tsx` (equalizer 5 słupków, licznik `0:00` -> `0:04`, nowy komunikat nagrywania), zweryfikowano zrzuty `360×780` i `1280×820` w headless Chromium oraz uruchomiono `make format && make check`.

## 2026-11-14 — przełącznik czterech motywów („Grafit”, „Karbon”, „Krem”, „Szałwia”)

- **Co zrobiono:**
  - `frontend/src/lib/designVariants.ts`, `frontend/src/components/DesignSwitcher.tsx`, `frontend/src/App.tsx`, `frontend/src/main.tsx`: wdrożono przełącznik 4 motywów (`v8` „Grafit”, `karbon` „Karbon”, `krem` „Krem”, `szalwia` „Szałwia”) z kontekstem `DesignVariantProvider`, inicjalizacją z parametru `?design=` lub `localStorage` (`gogdansk:design-variant`), bezpiecznym fallbackiem do `v8`, pływającym paskiem `role="toolbar"` na mapie oraz w nagłówku na podstronach (`#/trasy`), obsługą klawiatury (`ArrowLeft`/`ArrowRight`/`Home`/`End`, roving `tabindex` podążającym za fokusem, wsparciem RTL).
  - `frontend/src/styles/variants.css`, `frontend/src/styles/karbon.css`, `frontend/src/styles/krem.css`, `frontend/src/styles/szalwia.css`, `frontend/src/components/MapView.tsx` (`ROUTE_COLORS`): przygotowano palety i warianty kolorów na mapie i kartach dla wszystkich motywów; naprawiono kontrast tekstu na szałwiowym banerze (`.banner__sub`), spójność `.design-switcher` na podstronach, wyraźną ramkę aktywnej pigułki i kontrastowy fokus w motywie „Krem”, pełne wsparcie `@media (forced-colors: active)`, a także stylizację stanów `.voice-overlay` (`.voice__chip`, `.voice__proposal`, `:focus-visible`, `.voice-overlay .notice a`, `.voice__progress` oraz zachowanie karmazynowej otoczki nagrywania `.voice__mic-wrap--recording` dzięki wykluczeniu spoczynkowych nadpisań halo i pierścieni).
  - `frontend/src/components/DesignSwitcher.test.tsx`, `frontend/src/App.test.tsx`, `frontend/src/components/MapView.test.tsx`: dodano i zaktualizowano testy zachowania dla wyboru motywów, persystencji `?design=` / `localStorage`, odporności na błędy storage, synchronizacji `DesignVariantProvider`, nawigacji klawiaturą z roving `tabindex` oraz kolorów tras na mapie.
- **Decyzja i powód:** w bazowym arkuszu `index.css` część stylów nakładki głosowej i banera miała zapisane na sztywno jasne barwy pod ciemny motyw; nadpisanie ich per `[data-design]` oraz ograniczenie kolorystycznych reguł `.voice__halo`/`.voice__wave-ring` do stanu spoczynku `:not(.voice__mic-wrap--recording)` pozwala zachować czytelność na jasnych tłach („Krem”, „Szałwia”) bez utraty sygnalizacji nagrywania i bez zmiany domyślnego zachowania w „Graficie” (`v8`). W `DesignSwitcher` zrezygnowano z przechwytywania `ArrowUp`/`ArrowDown` i dodano podążający `tabindex="0"` zgodnie z wytycznymi `modern-web-guidance` dla poziomego paska narzędzi.
- **Weryfikacja:** inspekcja wizualna w headless Chromium (`1280×820` i `360×780`, trasa Srebrna → Molo Brzeźno oraz nakładka głosowa we wszystkich 4 motywach — brak nakładania się paska na panel i kontrolki zoomu, brak przewijania poziomego), `make format` oraz `make check`.

## 2026-11-14 — usunięcie stylu „Karbon” i korekta palet „Krem” oraz „Szałwia”

- **Co zrobiono:**
  - Usunięto motyw `karbon` („Karbon”): skasowano `frontend/src/styles/karbon.css`, usunięto import z `frontend/src/main.tsx`, zawężono `DesignVariantId` i `DESIGN_VARIANTS` w `frontend/src/lib/designVariants.ts` do `v8 | krem | szalwia` (stare wartości `?design=karbon` oraz zapisane w `localStorage` bezpiecznie spadają do `v8`), usunięto wariant z `frontend/src/styles/variants.css` i `ROUTE_COLORS_BY_DESIGN` w `frontend/src/components/MapView.tsx`.
  - W motywie „Krem” (`frontend/src/styles/krem.css`, `variants.css`, `MapView.tsx`) zastąpiono niebieskie akcenty kolorami brązowymi projektu (`#3b2418` `--kr-brown`, `#523424` `--kr-brown-hover`, `#6c4f3e` `--kr-brown-muted`) oraz kremem (`#f2e8da` `--kr-cream`) na ciemnym brązie, obejmując m.in. spoczynkowy przycisk mikrofonu, fokus pola tekstowego asystenta, pigułki `.line--tram`, markery mapy i paski postępu.
  - W motywie „Szałwia” (`frontend/src/styles/szalwia.css`, `variants.css`, `MapView.tsx`) zastąpiono pomidorową czerwień (`--sz-tomato*`) szmaragdowo-iglastą zielenią (`#1f6338` `--sz-green-cta`, `#2b7a48` `--sz-green-bright`, `#174c2a` `--sz-green-hover`) zachowując semantyczne błędy (`--danger`, `.notice--error`).
  - W obu motywach (`krem.css`, `szalwia.css`) pozostawiono bez zmian karmazynowo-różowy kolor przycisku mikrofonu w stanie aktywnego nagrywania (`aria-pressed="true"`, `.voice__mic-wrap--recording`, `.voice-overlay__dot`, `.voice-overlay__timer`), wykluczając go przez `:not([aria-pressed='true'])` i `:not(.voice__mic-wrap--recording)`.
  - Zaktualizowano testy w `frontend/src/components/DesignSwitcher.test.tsx`, `frontend/src/App.test.tsx` i `frontend/src/components/MapView.test.tsx` (3 warianty, fallback z `karbon` do `v8`, brązowe/zielone kolory polilinii na mapie).
- **Decyzja i powód:** w „Kremie” białe/kremowe znaki na `#3b2418` (`.brand__go`, aktywny link w `nav`, `.banner__pill`) odwrócono na `--kr-cream` z brązowym tekstem (`11.94:1`), ponieważ użycie brązu na brązowym tle zlikwidowałoby kontrast. W „Szałwii” dobrano `#1f6338` zamiast oliwkowego `--sz-forest` (`#2e4226`), aby odróżnić linię tramwajową od autobusowej i utrzymać kontrast tekstu >= `4.5:1` na jasnych kartach (`7.24:1` na bieli, `6.64:1` na `--sz-paper`) oraz >= `3:1` dla obramowań na `--sz-sage` (`3.07:1`). Wykluczenie `:not([aria-pressed='true'])` zapobiega nadpisaniu stanu nagrywania przez spoczynkowy hover/kolor mikrofonu.
- **Weryfikacja:** inspekcja w headless Chromium (`1280×820` i `360×780`, style obliczone i zrzuty ekranu dla `krem`, `szalwia`, `v8` w spoczynku i podczas nagrywania mikrofonu — brak przewijania poziomego na mobile, zachowany karmazynowy stan nagrywania), `make format` oraz `make check`.

## 2026-11-14 — poprawa czytelności i rozróżnialności „Autobus / Tramwaj / Pieszo” w stylach „Krem” i „Szałwia”

- **Co zrobiono:**
  - `frontend/src/styles/variants.css`: podniesiono widoczność paska legendy `.map-hud` i `.map-hud--panel` dla motywów `krem` i `szalwia` (`html:is([data-design='krem'], [data-design='szalwia'])`): jaśniejsze tło `--surface`, większe etykiety (`0.82rem`, `font-weight: 700`), większe i wyraźniejsze próbki (`24px × 6px`), obrys krawędzi dla tramwaju oraz symetryczny trzyczęściowy wzór kropkowany dla pieszego (`23px × 5px`, oparty o `--walk`).
  - `frontend/src/styles/krem.css` i `frontend/src/components/MapView.tsx`: rozdzielono wizualnie autobus (`#3b2418` espresso), tramwaj (`--kr-caramel` `#aa5a16` ciepły karmel z obrysem `#8a4710`) i pieszo (`--kr-walk` `#635952`), obejmując legendę, pigułki linii, pasek etapów `.fusion-bar`, etapy piesze `.transit-step--walk`, pinezkę `.map-pin--via` oraz kolory ścieżek na mapie (`ROUTE_COLORS_BY_DESIGN`).
  - `frontend/src/styles/szalwia.css`, `frontend/src/components/MapView.tsx` i `frontend/src/components/MapView.test.tsx`: rozdzielono autobus (`--sz-bus` `#20341a` ciemny las), tramwaj (`--sz-tram` `#269e58` jasna szmaragdowa zieleń z obrysem `#197a42` i ciemnym tekstem `--sz-ink`) oraz pieszo (`--sz-walk` `#4e5851` neutralny grafitowo-zielony łupek), zachowując niezmienione `--sz-green-cta` na przyciskach/nagłówku i niezmieniony kolor mikrofonu podczas nagrywania.
- **Decyzja i powód:** wcześniej w obu jasnych motywach wszystkie trzy środki transportu miały zbliżoną niską jasność lub wręcz ten sam odcień brązu (`#6c4f3e`), a paski legendy o wysokości `4px` na przygaszonym tle `--glass-card` zlewały się ze sobą. Wprowadzenie karmelu w „Kremie” (`4.66:1` z `--kr-card`) i szmaragdu z ciemnym tekstem `--sz-ink` w „Szałwii” (`4.74:1` tekstu na `.line--tram`, `3.90:1` kontrastu względem `--sz-bus` i `3.43:1` na bieli) wyraźnie oddziela środki transportu przy zachowaniu zgodności z paletami obu motywów oraz progów WCAG AA.
- **Weryfikacja:** inspekcja wizualna zrzutów ekranu i stylów obliczonych w headless Chromium (`krem`, `szalwia`, `v8`), `make format` oraz `make check`.

## 2026-11-14 — ujednolicenie dolnego paska legendy w „Graficie” i prototyp animacji nagrywania głosu (`v8`)

- **Co zrobiono:**
  - `frontend/src/styles/variants.css`: usunięto zawężenie stylów `.map-hud` i `.planner .map-hud--panel` tylko do `krem` i `szalwia`, dzięki czemu motyw `v8` („Grafit”) ma identyczne wymiary czcionki (`0.82rem`, `font-weight: 700`), odstępy, tło `--surface` i próbki (`24px × 6px`, kropkowane pieszo `23px × 5px`) jak pozostałe style.
  - `frontend/src/components/VoiceAssistant.tsx`, `frontend/src/index.css`, `frontend/src/styles/grafit.css`: wdrożono wyłącznie dla motywu `v8` („Grafit”) prototyp animacji nagrywania z zachowaniem koloru przycisku mikrofonu (`.voice__mic--recording`): wypełnioną ikonę mikrofonu w środku, rozświetloną aureolę `.voice__halo`, świetlisty pierścień `.voice__wave-ring--1` oraz dwa symetryczne boczne skrzydła fali dźwiękowej (`RecordingWaveWing`, po 10 zaokrąglonych słupków `.voice__wing-bar`) animowane wyłącznie przez `transform` i `opacity` w `@media (prefers-reduced-motion: no-preference)` z kaskadowym opóźnieniem `sibling-index()` i fallbackiem `--sibling-index`.
  - `frontend/src/components/VoiceAssistant.test.tsx`: dodano asercje dla skrzydeł fali w `v8` (w tym gałęzi `CSS.supports` dla `sibling-index()`) oraz potwierdzono zachowanie dotychczasowego 5-słupkowego equalizera w motywach nieprototypowych (`krem`).
- **Decyzja i powód:** prototyp umieszczono na pojedynczym stylu (`v8` „Grafit”) w ciemnej nakładce `.voice-overlay`, aby użytkownik mógł ocenić estetykę przed ewentualnym wdrożeniem w `krem` i `szalwia`. Wykorzystano `transform: scaleY()` z `sibling-index()` (plus fallback `--sibling-index` chroniony przez `CSS.supports(...)`) zgodnie z wytycznymi `modern-web-guidance` (`motion` i `dynamic-sibling-animations`), pozostawiając statyczną sylwetkę fali przy `prefers-reduced-motion: reduce`.
- **Weryfikacja:** inspekcja wizualna zrzutów ekranu w headless Chromium (`v8-main.png`, `v8-voice-recording.png` oraz `krem`/`szalwia`), `make format` oraz `make check`.

## 2026-11-14 — ujednolicenie kształtów kontrolek w „Graficie” i wdrożenie animacji nagrywania we wszystkich stylach

- **Co zrobiono:**
  - `frontend/src/styles/grafit.css`: ujednolicono zaokrąglenia (`border-radius: 999px`) dla `nav`, `nav a`, `.voice-trigger`, `.button`, `.segmented` oraz `.segmented__item span` (zastępując `10px`/`7px` pigułkami spójnymi ze stylami `krem` i `szalwia`) oraz usunięto tymczasowy blok prototypu po przeniesieniu reguł wspólnych.
  - `frontend/src/components/VoiceAssistant.tsx`, `frontend/src/index.css`: rozszerzono animację fali dźwiękowej (`RecordingWaveWing` + wypełniona ikona `MicIcon` + korona `.voice__wave-ring--1`/`--2` + aureola `.voice__halo`) na wszystkie motywy, przenosząc wspólny arkusz do `index.css` sparametryzowany zmiennymi CSS (`--voice-wing-bg`, `--voice-wing-glow`, `--voice-halo-recording`, `--voice-ring-border`, `--voice-ring-bg`, `--voice-ring-shadow`, `--voice-outer-ring-border`) i usuwając nieużywany `RecordingEqualizer` oraz klasy `.voice__equalizer` / `.voice__eq-bar`.
  - `frontend/src/styles/krem.css`, `frontend/src/styles/szalwia.css`: zdefiniowano zmienne `--voice-*` dopasowane kolorystycznie do jasnych teł (ciepły karmel `#c46a1a`→`#8a4710` dla „Kremu” oraz szmaragdowo-leśna zieleń `#269e58`→`#174c2a` dla „Szałwii” z kontrastem słupków >= `3.15:1` wobec tła nakładki), pozostawiając bez zmian karmazynowo-różowy przycisk mikrofonu podczas nagrywania (`.voice__mic[aria-pressed='true']`), kropkę i timer.
  - `frontend/src/components/VoiceAssistant.test.tsx`: zaktualizowano testy pod wspólne skrzydła fali we wszystkich motywach (`krem`, `szalwia`, `v8`) oraz pokryto obie ścieżki `CSS.supports('animation-delay: calc(sibling-index() * 0.1s)')` (`true` bez ręcznego indeksu i `false` z fallbackiem `--sibling-index`).
- **Decyzja i powód:** zamiast duplikować ok. 180 wierszy reguł CSS fali w trzech plikach motywów, wydzielono jedną wspólną implementację w `index.css` sterowaną siedmioma zmiennymi `--voice-*` (domyślnie bursztynowo-pomarańczowymi jak w prototypie `v8`), zachowując reguły `:not(.voice__mic-wrap--recording)` dla stanu spoczynku oraz wyraźny karmazynowy sygnał nagrywania na przycisku mikrofonu.
- **Weryfikacja:** inspekcja wizualna zrzutów ekranu i stylów obliczonych w headless Chromium (`v8-main.png`, `krem-main.png`, `v8-voice-recording.png`, `krem-voice-recording.png`, `szalwia-voice-recording.png`), `make format` oraz `make check`.

## 2026-11-14 — dojście po ulicach, etap 1 (dane i router)

- **Co zrobiono:** moduły `walk_profile`, `walk_graph`, `walk` (format zwarty CSR), `walk_store`, klient `overpass`, CLI `build_walk` (`make data-walk`), ustawienia `WALK_DB_PATH` i `WALK_INNER_PENALTY`, testy `tests/test_walk.py` (graf syntetyczny: rzeka z mostem, prywatny skrót, kara ×2 za ścieżkę w kwartale, schody, snapping, plik grafu, Overpass, CLI).
- **Pełny build:** cały obszar przystanków (54,2259–54,4868 N, 18,3351–18,9542 E), 9 kafelków, 33 min, 405 290 węzłów, 442 064 odcinków (137 864 ścieżek w kwartale), plik 23,3 MB, szczyt pamięci budowy 352 MB.
- **Weryfikacja:** backend 1029 testów, pokrycie 99,71%, ruff i mypy zielone. **Nie zmierzono jeszcze** pamięci grafu w działaniu (cel < 80 MB), czasu wczytania ani parytetu z prototypem; integracja z wyszukiwaniem to etap 2. Frontend nie był ruszany.

## 2026-11-14 — dojście po ulicach, etap 1: pomiary i parytet

- **Pomiary** na pełnym `backend/data/walk.sqlite` (405 290 węzłów, 442 064 odcinków): wczytanie pliku 0,25 s + budowa `WalkGraph` 0,80 s; pamięć grafu w działaniu **ok. 27 MB** (tracemalloc; cel < 80 MB), szczyt RSS przy wczytywaniu 176 MB (chwilowy); `snap` ≤ 0,6 ms, `reach(…, 1125 m)` 0,1–5,8 ms (cel < 20 ms), do ok. 9,7 tys. węzłów w zasięgu.
- **Parytet z prototypem** (1 715 par przystanków z tabeli `footpaths`, centrum): 0 tras krótszych niż linia prosta, mediana droga/linia **1,39** (jak w prototypie), trasy z > 50 m ścieżek w kwartale **9,4%** (cel ≤ 10%), > 150 m 1,4%; 2,0 ms na trasę z rekonstrukcją.
- **Nie sprawdzono:** próby „budynki w głębi osiedli → przystanek ≥ 80%” (wymaga pobrania budynków z Overpass, `fetch_buildings.py`) i wpływu na opóźnienie zapytania (to etap 2). Skrypty pomiarowe były jednorazowe (scratchpad), nie są w repozytorium.
- **Decyzja:** etap 1 uznany za domknięty; etap 2 (integracja w `journey_search`, `footpaths`, `via`, `walk_only`, `stop_board`) po uzgodnieniu z Janem.

## 2026-11-14 — trasa autobusu/tramwaju wzdłuż ulic (ADR 0009)

- **Co zrobiono:** `make data-shapes` (`app/cli/build_shapes.py`, `app/services/shapes.py`) importuje `shapes.txt` do `backend/data/shapes.sqlite` (1 471 kształtów, 95 520 kursów, 16,8 MB); `RideLegOut.shape` wypełnia `journey_service`; `frontend/src/lib/mapGeometry.ts` rysuje `shape`, a bez niego stare linie po przystankach. Testy: `backend/tests/test_shapes.py`, `mapGeometry.test.ts`.
- **Decyzja i powód:** osobny plik zamiast zmiany schematu `timetable.sqlite`: nie wymaga ponownego pobierania GTFS i nie psuje rdzenia, gdy pliku brak (zasada z ADR 0003). Frontend: jedna zmiana w `mapGeometry.ts` i typie, bez ruszania stylów.
- **Sprawdzono:** na prawdziwych danych linia 6 i 12 (8 przystanków) dostają ok. 49 punktów przebiegu. Nie oglądano jeszcze mapy w przeglądarce.

## 2026-11-14 — dojście po ulicach, etap 2 (integracja w wyszukiwaniu)

- **Co zrobiono:** `app/services/walker.py` (`StreetWalker.nearby/between`, `street_footpaths`), `TimetableCatalog.walker()`, `warm_up` i przejścia po ulicach przy wczytaniu rozkładu, `walker` w `search_variants` (źródła/cele, punkt „Przez”, „idź pieszo”) i w `stop_board`; `tests/test_walker.py` (rzeka z mostem, limit 40 źródeł, odwrót do linii prostej, uszkodzony plik grafu, `warm_up`); w `tests/conftest.py` autouse, żeby testy nie czytały prawdziwego `walk.sqlite`.
- **Decyzje i powód:** przejścia przeliczane przy pierwszym wczytaniu rozkładu, a nie w `make data` (baza rozkładu niezależna od grafu, bez podnoszenia wersji schematu); `warm_up` w wątku przy starcie (pierwsze zapytanie 3,2 s bez rozgrzania). Szczegóły i odstępstwa: koniec ADR 0008.
- **Sprawdzono:** `make check` zielony (backend 1049 testów, 99,55%; frontend 219); na prawdziwych danych mediana zapytania 370 → 445 ms (+75 ms, kryterium +100 ms). Nie sprawdzono na mapie ani porównania z planerem ZTM; kreska piesza w UI nadal prosta (etap 3).

## 2026-11-14 — dojście po ulicach, etapy 3–4 (kreska na mapie i ocena)

- **Co zrobiono:** `WalkLegOut.path` i `method` (`app/schemas/api.py`), `_walk_geometry` w `journey_service.py` (przez pinezkę C, odwrót do prostej), `Walker.path` / `StreetWalker.path` w `walker.py`; frontend: `mapGeometry.ts` rysuje `leg.path`, typ `WalkLeg` w `api/types.ts`; testy w `tests/test_walker.py` i `mapGeometry.test.ts`.
- **Ocena na próbie budynków** (pobrane z Overpass jednorazowo do katalogu tymczasowego, nie do repozytorium): 84% dojść z głębi osiedli, 10% tras z > 50 m cudzych ścieżek, 0 krótszych niż linia prosta (liczby w ADR 0008).
- **Sprawdzono ręcznie:** w przeglądarce trasa Dworzec Główny → GPZ Politechnika: linia 199 i dojście pieszo idą po ulicach i ścieżkach.

## 2026-11-14 — wdrożenie na VPS (jpajak479.pl/gogdansk)

- **Co zrobiono:** `FRONTEND_DIST` w `app/config.py` i `app/main.py` (API serwuje zbudowany frontend, test w `tests/test_walker.py`); `deploy/gogdansk/{Dockerfile,docker-compose.yml,README.md}`; na serwerze `/opt/apps/gogdansk` (kontener `gogdansk_app`, `127.0.0.1:3004`, limit 512M, `read_only`, użytkownik 65534), dane: `timetable`, `walk`, `shapes` (.sqlite, 140 MB); nginx: `location = /gogdansk` i `location ^~ /gogdansk/` w `sites-available/default` (po `nginx -t`, z kopią pliku).
- **Decyzje i powód:** jeden kontener z API i frontendem (bez drugiego serwera i CORS), frontend budowany lokalnie (RAM serwera); asystent AI wyłączony, bo nie ma klucza konta usługi (tworzy go Jan); inne aplikacje bez zmian.
- **Sprawdzono:** `/gogdansk/` i `/api/v1/health` 200, wyszukiwanie z dojściem po ulicach i `shape` działa, dane live włączone, pozostałe aplikacje (`/autobusy`, `/remanent/`, `/ogrzewanie/`, `/youtube/`) odpowiadają 200; w przeglądarce trasa Dworzec Główny → GPZ Politechnika rysuje się po ulicach, pamięć kontenera ok. 160 MB.

## 2026-11-14 — asystent głosowy na VPS

- **Co zrobiono:** na serwerze klucz konta usługi (`/opt/apps/gogdansk/secrets/sa-key.json`, 0600, właściciel 65534) i `GOOGLE_CLOUD_PROJECT` w `.env`; `deploy/gogdansk/{Dockerfile,docker-compose.yml}`: `openssl` w obrazie (podpis asercji), zmienne Gemini/Vertex, montowanie `/secrets` tylko do odczytu; nginx `client_max_body_size 2m` dla `/gogdansk/` (nagranie WAV w base64).
- **Powód:** po wdrożeniu asystent zwracał 503 `assistant_disabled` (brak konfiguracji); obraz `python:slim` nie ma `openssl`, a klient konta usługi go wymaga.
- **Sprawdzono:** zapytanie tekstowe do `https://jpajak479.pl/gogdansk/api/v1/assistant` zwraca propozycję trasy (HTTP 200). Nagrania z mikrofonu nie testowałem (wymaga przeglądarki z mikrofonem).

## 2026-11-14 — poprawki po review tras po ulicach

- **Co zrobiono (z `RAPORT_REVIEW_2026-11-14_trasy_po_ulicach.md`):** `clip_shape` wybiera parę w kolejności przejazdu (pętle); `_nearby` rozróżnia „punkt w sieci, nic w zasięgu” od „poza siecią”; `between` zwraca czas ponad limitem zamiast zaniżonej linii prostej; `stop_board` sortuje po czasie po ulicach; limity egzekwowane na końcowym odcinku, limit przejść to koszt równoważny; `StreetWalker.footpaths` zamiast pól prywatnych, blokady `_stop_snaps`/graf/przejścia, wątek `warm_up` zapisany i zamykany w `lifespan`; `_walk_geometry` (remis, `via` bez grafu, tylko odcinki przy starcie/celu, deduplikacja punktów); izolacja `shapes.sqlite` w `tests/conftest.py`; atomowy zapis grafu i cache Overpass, `shapes.py` (błędy ZIP, uszkodzony blob), `floor` w siatce, `sleep` po ostatniej próbie Overpass; `.env.example`; korekty dokumentacji.
- **Decyzja i powód:** naprawiono to, co zmieniało wynik dla użytkownika (zad. 1–3, 7) lub było tanie; nie robiono pokazywania `method` na froncie, połączenia SQLite w `shapes.py` ani testów współbieżności (kruche, bez wpływu na wynik).
- **Sprawdzono:** `make check` zielony (backend 1061 testów, 99,56%; frontend 220); nowe testy w `tests/test_walker.py`. Poprawki **nie są wdrożone na VPS**.

## 2026-11-14 — wdrożenie poprawek po review na VPS

- **Co zrobiono:** przebudowa kontenera `gogdansk_app` z nowym `backend/app` i `frontend-dist` (dane, klucz i `.env` bez zmian); raport: `RAPORT_WDROZENIA_2026-11-14.md`.
- **Sprawdzono:** `/gogdansk/`, API, trasy z `method: streets`, `/stops/nearby`, asystent (tekst) 200; pozostałe aplikacje na serwerze odpowiadają 200 i nie były restartowane.

## 2026-11-14 — domyślny styl: Szałwia

- **Co zrobiono:** `DEFAULT_DESIGN_VARIANT = 'szalwia'` (`frontend/src/lib/designVariants.ts`), `data-design="szalwia"` w `frontend/index.html` (bez migotania przed startem Reacta); testy `DesignSwitcher.test.tsx`, `App.test.tsx`, `MapView.test.tsx` dostosowane (domyślne kolory tras ze stylu Szałwia).
- **Uwaga:** osoby, które już wybrały styl, zachowują wybór w `localStorage` (`gogdansk:design-variant`); domyślny dotyczy nowych odwiedzin. Wdrożono na VPS (tylko `frontend-dist`, 19:5x): `https://jpajak479.pl/gogdansk/` ładuje się w stylu Szałwia.

## 2026-11-14 — szybszy asystent (czas odpowiedzi ok. 17 s → ok. 6,5 s)

- **Co zrobiono:** `thinkingLevel` dla Gemini 3 (`backend/app/clients/gemini.py`, `config.py`, `main.py`, `GEMINI_THINKING_LEVEL`, domyślnie `low`), skrócona pętla przez instrukcję systemową (`app/services/assistant.py`); testy w `tests/test_assistant.py`; opis i pomiary w ADR 0007.
- **Decyzja i powód:** największy koszt to liczba i „myślenie” wywołań modelu, nie nasze narzędzia; `minimal` nie był szybszy od `low`, więc wybrano `low` (mniejsze ryzyko gorszego rozumienia).
- **Sprawdzono:** 4 zapytania na żywo przez Vertex AI (tekst), wyniki poprawne (propozycje lub pytanie dla „nad morze”). Mikrofon nie był mierzony. **Wdrożono na VPS** (tylko `backend/app`): pierwsze zapytanie po restarcie 12,3 s (zimny start), kolejne ok. 5 s.

## 2026-11-14 — domknięcie uwag po review raportu wdrożenia (lokalnie)

- **Co zrobiono:**
  - `backend/app/services/shapes.py`: `ShapeStore` przepisany na jedno leniwe połączenie SQLite w trybie tylko do odczytu pod `threading.Lock` (z `_close_locked()` i `close()`); w `clip_shape` dodana funkcja `_reversed_at_vertex`, odrzucająca (`None`) przypadek dwóch przystanków przy tym samym wierzchołku (`first == last`) ułożonych wstecz wzdłuż lokalnej stycznej (`< -5.0 m`), przy zachowaniu pętli/składania stycznej o zerowej długości.
  - `backend/app/services/catalog.py`, `backend/app/main.py`, `backend/tests/conftest.py`: dodano `TimetableCatalog.close()`, wywoływane w `lifespan` przy zamykaniu aplikacji oraz w fixturach testowych.
  - `frontend/src/components/VariantCard.tsx`, `frontend/src/components/components.test.tsx`: widoczna etykieta metody szacunku dojścia (`walkEstimateText(leg.method)` → `(szacunek po ulicach)` / `(szacunek w linii prostej)` / `(szacunek)`).
  - Testy (`backend/tests/{test_shapes,test_walker,test_review_regressions,test_walk}.py`): zamknięto wszystkie 3 wycieki `ResourceWarning: unclosed database` (`contextlib.closing`), dopisano testy dla brakujących gałęzi `walker.py`, zawracania przy wspólnym wierzchołku w `clip_shape`, ponownego użycia połączenia i `close()` w `ShapeStore`, integracji `plan_journeys(..., via=...)` ze `StreetWalker` oraz deterministycznego testu współbieżności (`ThreadPoolExecutor` + `Barrier` na `TimetableCatalog`, `ShapeStore` i `StreetWalker`).
  - Dokumentacja: zaktualizowano `RAPORT_WDROZENIA_2026-11-14.md`, `docs/adr/{0008,0009}-*.md`, `CLAUDE.md` i `README.md`.
- **Sprawdzono:** `make check` zielony (backend `1067 passed`, `0 ResourceWarning`, pokrycie `99.68%`, `walker.py`/`shapes.py`/`stop_board.py`/`catalog.py` 100%; frontend `221 passed`, `build` OK). Zmiany są lokalne — czekają na kolejny build i wgranie na VPS (tak jak `szybszy asystent` z poprzedniego wpisu).

## 2026-11-14 — nawigacja przy otwartym asystencie i kursor logo

- **Co zrobiono:** `frontend/src/pages/MapPage.tsx`: kliknięcie linku „Mapa” / „Moje trasy” w nagłówku zamyka nakładkę asystenta (wcześniej adres się zmieniał, ale nakładka zasłaniała kartę, więc przyciski wyglądały na martwe); `frontend/src/index.css`: `cursor: default` na logo i nazwie GoGdańsk; test w `MapPage.test.tsx`.
- **Sprawdzono:** `make check` zielony. Wdrożono na VPS (tylko `frontend-dist`).

## 2026-11-14 — czytelność nakładki głosowej w Kremie i Szałwii, widoczna ikona mikrofonu

- **Co zrobiono:** `frontend/src/styles/{krem,szalwia}.css`: `.voice-overlay` dostaje ciemny kolor tekstu (`--kr-brown`, `--sz-ink`), dzięki czemu „Usłyszałem: …” i odpowiedź asystenta (`.voice__heard`, `.voice__message`, wcześniej dziedziczące biel z `index.css`) są czytelne na jasnym tle; usunięto reguły ukrywające przycisk mikrofonu przy otwartej nakładce (`opacity: 0` w `index.css`, `krem.css`, `szalwia.css`, `grafit.css`).
- **Sprawdzono:** w przeglądarce (dev) po otwarciu nakładki: kolor tekstu Krem `rgb(59,36,24)`, Szałwia `rgb(24,35,21)`, Grafit jasny; przycisk mikrofonu ma `opacity: 1`; `make check` zielony. Wdrożono na VPS (tylko `frontend-dist`).

## 2026-11-14 — rozbudowane wideo promocyjne Three.js w stylu Szałwia (`video-v2`)

### Co zrobiono
- Utworzono niezależny moduł [`video-v2/`](video-v2/README.md) bez modyfikowania istniejącego `video/`, `backend/` i `frontend/`.
- Zbudowano deterministyczny ekstraktor [`video-v2/scripts/extract_gdansk_data.py`](video-v2/scripts/extract_gdansk_data.py) eksportujący do `video-v2/data/gdansk.json` (`453 KB`) prawdziwe drogi OSM (`1266` głównych, `3540` lokalnych, `4611` pieszych), `585` przystanków ZTM, linię brzegową Zatoki Gdańskiej oraz realne kształty tras i ścieżki dojść pieszych z `TimetableCatalog`, `plan_journeys` i `nearby_stops`.
- Przygotowano scenariusz 14 scen w [`video-v2/script.json`](video-v2/script.json) obejmujący pełen zestaw funkcji GoGdańsk: porównanie odjazdów w oknie czasowym, wybór celu z autouzupełniania OSM i kliknięcia w mapę, algorytm RAPTOR (do 2 przesiadek, filtr pareto), rekomendację godziny wyjścia, 4 źródła czasu (`estimated`, `scheduled`, `realtime`, `user_rule`), tryb awaryjny „tylko rozkład” przy opóźnieniu, punkt pośredni „Przez”, trasowanie po chodnikach OSM i kształtach GTFS, „Moje trasy” i reguły użytkownika, asystenta głosowego AI (Gemini) ze skrzydłami fali, „Przystanki w pobliżu” oraz motywy (`Szałwia`, `Grafit`, `Krem`).
- Zaimplementowano scenę 3D w Three.js ([`world.js`](video-v2/src/world.js), [`camera.js`](video-v2/src/camera.js), [`scenes.js`](video-v2/src/scenes.js), [`main.js`](video-v2/src/main.js), [`style.css`](video-v2/src/style.css)): wielopunktowe ścieżki splajnowe kamery z zoomami FOV, paraboliczne przeloty `swoop`, przejścia `glass` i `iris`, przegubowe tramwaje i autobusy w kolorach stylu Szałwia, dynamiczne skalowanie pinów do dystansu kamery oraz animowane napisy bez aktywnego lektora.
- Przygotowano gotowość pod lektora ElevenLabs ([`tts.mjs`](video-v2/tts.mjs), [`.env.example`](video-v2/.env.example), automatyczne dopasowanie długości scen w [`timeline.mjs`](video-v2/timeline.mjs)) i deterministyczny renderer klatka-po-klatce w headless Chromium + `ffmpeg` ([`render.mjs`](video-v2/render.mjs)).
- Dodano 6 testów jednostkowych w [`video-v2/tests/video.test.mjs`](video-v2/tests/video.test.mjs) oraz dokumentację w [`video-v2/README.md`](video-v2/README.md).

### Decyzje
- Osobny katalog `video-v2/` zamiast edycji `video/` — zachowanie pełnej separacji od równoległych prac w `video/`.
- Domyślny render z dopracowanymi napisami (`LEAD = 0.45 s`, `TAIL = 0.95 s`) bez wywołań płatnego API ElevenLabs, z automatycznym przełączaniem na pomiary długości `audio/*.mp3` po dograniu ścieżki głosowej.
- Wszystkie animacje HUD oparto wyłącznie na `transform`, `opacity` i `clip-path`, stosując warstwy `@layer` w CSS bez globalnych resetów `*` (zgodnie z wytycznymi `modern-web-guidance`).

### Jak sprawdzono
- `cd video-v2 && npm test` — `6/6` testów jednostkowych zaliczonych (`chunkCaption`, `computeTimeline` z i bez lektora, schemat `script.json`, `evalCameraTrack`).
- `cd video-v2 && npm run stills` — wyrenderowano 28 stopklatek kontrolnych scen (`01`–`14`) i skorygowano kolejność wysokości warstw tras, skalowanie pinów w zbliżeniach oraz rozmieszczenie etykiet i nagłówków.
- `cd video-v2 && npm run render` — wygenerowano pełny film [`video-v2/out/gogdansk-szalwia.mp4`](video-v2/out/gogdansk-szalwia.mp4) (`4127` klatek, `137.57 s`, `1920x1080`, `30 fps`, H.264, `114 MB`).
- `make check` — pełny zestaw testów, pokrycia, lintera i typowania repozytorium.

## 2026-11-14 — trasa do Oliwy (OBC), okolica al. Grunwaldzkiej i przejścia z centralnym logo (`video-v2`)

### Co zrobiono
- Rozszerzono ekstraktor [`video-v2/scripts/extract_gdansk_data.py`](video-v2/scripts/extract_gdansk_data.py) na pas Oliwy i al. Grunwaldzkiej (`BOUNDS = (54.342, 54.432, 18.552, 18.675)`), dodając rzeczywiste punkty (`obc`, `olivia_star`, `hala_olivia`, `mcdonalds`, `alchemia`, `ug`) oraz policzone przez `plan_journeys` trasy z Plaży w Brzeźnie pod Olivia Business Centre (`brzezno_obc`, `brzezno_oliwa`) i wygenerowano odświeżony plik `video-v2/data/gdansk.json` (`567 KB`).
- Dodano bryły orientacyjne w [`video-v2/src/world.js`](video-v2/src/world.js): kompleks **Olivia Business Centre** z logotypem z [`video-v2/assets/xelerit-logo.png`](video-v2/assets/xelerit-logo.png) zamontowanym od frontu al. Grunwaldzkiej (tekstura wczytywana deterministycznie przed startem sceny w [`main.js`](video-v2/src/main.js)), wieżowiec **Olivia Star**, **Halę Olivia**, pawilon i pylon **McDonald's** przy skrzyżowaniu Kołobrzeskiej z al. Grunwaldzką oraz **Alchemię**.
- Przebudowano scenę `10_trasy` w [`video-v2/src/scenes.js`](video-v2/src/scenes.js) i jej czas (`min: 10.5 s` w [`script.json`](video-v2/script.json) bez wspominania firmy w napisach): autobus linii `122` jedzie z Brzeźna w stronę Oliwy, mija **McDonald's** i **Halę Olivia**, a kamera zjeżdża od frontu al. Grunwaldzkiej pod **Olivia Business Centre** z widoczną wieżą **Olivia Star** obok.
- Uproszczono kafelki legendy źródeł w scenie `06_zrodla` do pojedynczej etykiety (`szacunek`, `rozkład`, `na żywo`, `reguła`), zmieniono adres końcowy w scenie `14_outro` na `github.com/jpajak479/gogdansk` oraz dodano centralny medalion przejścia z logo aplikacji (`#wipe-logo`, `transition: "logo"` w [`index.html`](video-v2/src/index.html), [`style.css`](video-v2/src/style.css) i [`main.js`](video-v2/src/main.js)) i podtrzymano środkową fazę przejścia `glass`.
- Rozszerzono [`video-v2/src/camera.js`](video-v2/src/camera.js) (`projectToScreen` akceptuje też tablice `[x, y, z]`) oraz dopisano 3 testy zachowania w [`video-v2/tests/video.test.mjs`](video-v2/tests/video.test.mjs).

### Jak sprawdzono
- `cd video-v2 && npm test` — `9/9` testów jednostkowych i integracyjnych zaliczonych.
- `cd video-v2 && npm run stills` oraz klatki celowane (`06_zrodla_main`, przejścia `glass`/`logo`, przejazd koło McDonald's i Hali Olivia, zbliżenie frontowe na OBC i `14_outro_main`) — zweryfikowane wizualnie w Chromium bez kolizji etykiet.
- `cd video-v2 && npm run render` — wygenerowano finalne wideo [`video-v2/out/gogdansk-szalwia.mp4`](video-v2/out/gogdansk-szalwia.mp4) (`4130` klatek H.264 w `ffprobe`, `137.67 s @ 30 fps`, `1920x1080`, `117 MB`), sprawdzone dodatkowo klatkami z dekodera `ffmpeg`.
- `make check` — pełna kontrola repozytorium zielona (`1067` testów backendu, pokrycie `99%`, `223` testy frontendu, lint, typy i build).

## 2026-11-14 — przeniesienie rzeźby 3D logo Xelerit na wieżowiec Olivia Star (`video-v2`)

### Co zrobiono
- Wygenerowano wektorowe kontury znaków Xelerit w [`video-v2/src/xelerit-shapes.js`](video-v2/src/xelerit-shapes.js) (`XELERIT_SHAPES`: `5` ciemnych glifów z wewnętrznymi otworami obu liter `e`, `3` jasne glify `i`/`t` oraz proporcje `redBox`), zastępując wklejaną płaską teksturę pełną geometrią 3D.
- Przebudowano bryły Olivia Business Centre i wieżowca **Olivia Star** w [`video-v2/src/world.js`](video-v2/src/world.js): **Olivia Star** otrzymała dominującą wysokość nad sąsiednimi pawilonami `obc`, charakterystyczny skośny szczyt ze spójnymi żebrami elewacji, dwie iglice dachowe oraz gzyms nośny na wysokości `friezeY = 17.65`, na którym zamontowano przestrzenną rzeźbę 3D logotypu (`buildXelerit3DSculpture` oparte na `THREE.ExtrudeGeometry` z fazowaniem i rzutem cienia). Usunięto także płaski szyld z niższych budynków `obc` i zlikwidowano z-fighting na ich attykach (`parapet.position.y = wg.h + 0.1`).
- Skorygowano najazd kamery i moment wygaszania etykiet w scenie `10_trasy` w [`video-v2/src/scenes.js`](video-v2/src/scenes.js), tak aby finałowe zbliżenie po minięciu McDonald's i Hali Olivia płynnie obejmowało całą bryłę Olivia Star z ukośną koroną, iglicami i rzeźbą 3D logo.
- Dopisano test zachowania w [`video-v2/tests/video.test.mjs`](video-v2/tests/video.test.mjs) weryfikujący geometrię `XELERIT_SHAPES` (w tym wytłaczanie `THREE.ExtrudeGeometry` wszystkich 8 glifów z otworami w „e”) oraz osadzenie rzeźby na `places.olivia_star` zamiast płaskiej tablicy na `places.obc`.

### Jak sprawdzono
- `cd video-v2 && npm test` — `10/10` testów jednostkowych zaliczonych.
- `cd video-v2 && npm run stills` (`28` klatek kontrolnych scen `01`–`14`) oraz `cd video-v2 && npm run render` — wygenerowano [`video-v2/out/gogdansk-szalwia.mp4`](video-v2/out/gogdansk-szalwia.mp4) (`4130` klatek H.264 w `ffprobe`, `137.67 s @ 30 fps`, `1920x1080`, `118 MB`); klatki z dekodera (`99.2 s`, `135.8 s`) oraz `10_trasy_main.png` zweryfikowane wizualnie.
- Pełna kontrola repozytorium poprzez `make check`.

## 2026-11-14 — przygotowanie synchronizacji napisów i lektorki ElevenLabs (`/with-timestamps`, `video-v2`)

### Co zrobiono
- Przebudowano [`video-v2/tts.mjs`](video-v2/tts.mjs) na endpoint `/v1/text-to-speech/{voice_id}/with-timestamps` z ciągłością prozodii (`previous_text` / `next_text`), obsługą wariantów wymowy `spoken`, zapisem `<id>.align.json` obok MP3 oraz flagami CLI (`--list-voices`, `--add-voice`, `--voice`, `--only`, `--out-dir`, `--model`) pod odsłuch porównawczy dwóch wybranych głosów kobiecych; dodano też skrypt `voice:list` w [`video-v2/package.json`](video-v2/package.json).
- Rozszerzono [`video-v2/timeline.mjs`](video-v2/timeline.mjs) o `alignPath()` i `buildAlignedCaptions()` mapujące przedziały czasowe z ElevenLabs `.align.json` dokładnie na wyświetlane napisy (z zachowaniem fallbacku proporcjonalnego, gdy brak `.align.json`), a w [`video-v2/src/camera.js`](video-v2/src/camera.js) i [`video-v2/src/main.js`](video-v2/src/main.js) dodano `pickActiveCaption()` mostkujące krótkie pauzy wewnątrz sceny (`<= 0.48 s`) i eliminujące opóźnienie zmiany napisu.
- Dostrojono [`video-v2/script.json`](video-v2/script.json) pod ciepły emocjonalny głos kobiecy (`stability: 0.38`, `similarity_boost: 0.80`, `style: 0.38`, `use_speaker_boost: true`, `speed: 0.98`), pozostawiono „czas rzeczywisty” w scenie `06_zrodla` oraz dodano fonetyczne `spoken` m.in. dla `GoGdańsk`, `OpenStreetMap`, `RAPTOR` i `FastAPI`.
- W [`video-v2/render.mjs`](video-v2/render.mjs) dodano jednolite stereo `aformat`, wygładzenie brzegowe `afade` oraz normalizację EBU R128 (`loudnorm=I=-16:TP=-1.5:LRA=11`, `aresample=44100`).
- Przełączono [`video-v2/tts.mjs`](video-v2/tts.mjs) na oficjalne SDK `@elevenlabs/elevenlabs-js` (`ElevenLabsClient`, `convertWithTimestamps`) z ładowaniem klucza z `.env.local` przez `--env-file=../.env.local` w [`video-v2/package.json`](video-v2/package.json), ustawiono domyślny kobiecy głos `iCzRDxXsrROcDYzWimM9` oraz dodano obsługę camelCase/snake_case macierzy znaków w [`video-v2/timeline.mjs`](video-v2/timeline.mjs).
- Dopisano `3` nowe testy w [`video-v2/tests/video.test.mjs`](video-v2/tests/video.test.mjs) (`13/13` zaliczonych).

### Jak sprawdzono
- `npx -y @elevenlabs/cli@latest onboard check --answered --env-path .env.local` — status pozytywny (`api_key_source: "env_file"`, `sdk_declared: true`, `sdk_imported: true`).
- `cd video-v2 && npm test` — `13/13` testów zaliczonych (`chunkCaption`, `computeTimeline` z `.align.json` i fallbackiem, spójność `text`/`spoken` oraz `buildTtsRequestBody`, `normalizeAlignment`, `pickActiveCaption`, `XELERIT_SHAPES`).
- Próbny test filtra audio w `ffmpeg` (`aformat`, `afade`, `adelay`, `amix`, `loudnorm`, `aresample`, `apad`).

## 2026-11-14 — wygenerowanie lektorki ElevenLabs i finalnego wideo z dźwiękiem (`video-v2`)

### Co zrobiono
- Ukończono konfigurację ElevenLabs (`onboard test` `status: 200`, `next: "done"`) i wygenerowano komplet `14` nagrań MP3 oraz plików synchronizacji znakowej `<id>.align.json` w `video-v2/audio/` głosem `iCzRDxXsrROcDYzWimM9` (*Alicja – Warm & Understanding*, model `eleven_multilingual_v2`, `stability: 0.38`, `similarity_boost: 0.80`, `style: 0.38`, `use_speaker_boost: true`, `speed: 0.98`).
- Zbudowano oś czasu w `video-v2/out/timeline.json` (`14` scen, `154.88 s`, `hasVoice: true`, `hasAlignedCaptions: true`) i wyrenderowano pełne wideo ze zsynchronizowaną ścieżką dźwiękową [`video-v2/out/gogdansk-szalwia.mp4`](video-v2/out/gogdansk-szalwia.mp4).

### Jak sprawdzono
- Odsłuchano wszystkich `14` wygenerowanych ścieżek MP3 (wymowa `Go Gdańsk`, `ZTM Gdańsk`, `Open Street Map`, `Raptor`, `GTFS`, `Gemini`, `Fast API`, `React`, pauzy w `przez`/`zrodla` i tonacja) oraz zdekodowanych próbek audio z finalnego MP4 (`voiced_intro_mux.mp3`, `voiced_outro_mux.mp3`).
- `cd video-v2 && npm run stills && npm run render` — `4647` klatek wyrenderowanych bez błędów; `ffprobe` potwierdza wideo H.264 (`1920x1080`, `30 fps`, `4646` klatek, `154.87 s`, `133 MB`) oraz stereo audio AAC (`44100 Hz`, `2` kanały, `154.88 s`).
- Zweryfikowano zdekodowane klatki `voiced_109_2_olivia.png`, `voiced_152_1_outro.png` i stopklatkę `06_zrodla_main.png` pod kątem zgrania napisów, wizualizacji 3D Olivia Star z logo Xelerit i jednowartościowych etykiet.
- Końcowe `cd video-v2 && npm test`, `make check` i `onboard check` po zakończeniu edycji.

## 2026-11-15 — wielogłosowe rendery na Pulpit, wymowa „Goł Gdańsk”, dłuższe przejścia i wyrównanie pauz (`video-v2`)

### Co zrobiono
- W [`video-v2/script.json`](video-v2/script.json) zaktualizowano sceny `intro`, `problem`, `przez` i `outro`: dodano zapis fonetyczny `"Goł Gdańsk"` przy zachowaniu napisów ekranowych `"GoGdańsk"`, ustawiono treść `intro` na `"GoGdańsk to planer podróży komunikacją miejską oparty na prawdziwych rozkładach."`, uproszczono `outro` do `"GoGdańsk — wyjdź w najlepszym momencie."` (bez wyliczania FastAPI/React/Oracle) i poprawiono interpunkcję `przez` dla płynniejszej dykcji.
- W [`video-v2/timeline.mjs`](video-v2/timeline.mjs) oraz [`video-v2/render.mjs`](video-v2/render.mjs) dodano obsługę katalogu głosów `--audio-dir` (z walidacją ścieżki), automatyczne wykrywanie i normalizację cisz `detectSilences` / `buildAudioPlan` / `remapAudioTime` (przycinanie martwego początku i końca klipu, kompresja wewnętrznych przerw `> 0.44 s` do `0.32 s`) oraz proporcjonalne prologi/ogony przejść `sceneLead` / `sceneTail` i wielosegmentowy filtr `atrim`/`concat` w FFmpeg.
- W [`video-v2/src/main.js`](video-v2/src/main.js) i [`video-v2/src/camera.js`](video-v2/src/camera.js) wydłużono przejścia (`swoop` `blendDur = 1.8`, `#iris-ring` `1.00 s`, `#wipe-glass`/`#wipe-logo` `1.28 s` z wydłużonym o `+0.50 s` zatrzymaniem planszy GoGdańsk do `0.60 s`) oraz zsynchronizowano wyjścia elementów kończących scenę (`applyItemMotion`) z końcem wypowiedzi lektora.
- W [`video-v2/tests/video.test.mjs`](video-v2/tests/video.test.mjs) dopisano `4` testy zachowania (wymowa fonetyczna `"Goł Gdańsk"`, obsługa `--audio-dir`, zaktualizowane `intro`/`outro` + wydłużone przejścia i sprawdzenie składni `src/main.js`, oraz `buildAudioPlan` / `remapAudioTime`).
- Wygenerowano nagrania TTS i wyrenderowano `4` pełne wersje MP4 (`1920x1080`, `30 fps`, H.264 + AAC `44100 Hz` stereo) na Pulpit dla głosów `Agnieszka` (`mQq2zdGT1zEfDbh8W95l`, `143.23 s`), `Paweł` (`RtGWWRLC1ZJ84y6ec48N`, `135.81 s`), `Adam` (`XSd8X5P5uGhOLs5SA0Wr`, `139.63 s`) i `Irek` (`yeOapfWYEXqVf0eEXcQS`, `150.34 s`).

### Jak sprawdzono
- `cd video-v2 && npm test` — wszystkie `17/17` testów przeszły poprawnie.
- `ffprobe` na wszystkich `4` wyrenderowanych plikach MP4 na Pulpicie potwierdził poprawne strumienie wideo H.264 (`1920x1080`, `30 fps`) oraz audio AAC stereo (`44100 Hz`), a próbka ciszy potwierdziła wyrównane przerwy między scenami.
- Odsłuchano wyrenderowanych ścieżek (m.in. `intro` dla Adama, `outro` dla Pawła) i sprawdzono wyekstrahowane klatki (`agnieszka_intro.jpg`, `agnieszka_wipe_logo.jpg`, `agnieszka_outro.jpg`) pod kątem planszy przejścia GoGdańsk, napisów ekranowych i wymowy `"Goł Gdańsk"`.
- Po decyzji użytkownika o pozostawieniu wyłącznie głosu `Irek` (`yeOapfWYEXqVf0eEXcQS`) usunięto pliki MP4 oraz podkatalogi audio dla głosów `Agnieszka`, `Paweł` i `Adam` z Pulpitu, `video-v2/out/` i `video-v2/audio/`, a ponowny `ffprobe` potwierdził nienaruszony plik `gogdansk-szalwia-irek-yeOapf.mp4` (`150.34 s`, `131100575` B).
- W [`video-v2/tts.mjs`](video-v2/tts.mjs) dodano flagi `--stability`, `--style` i `--no-next`, wygenerowano na nowo nagrania `intro` i `warianty` dla `Irek` (`--stability 0.68 --style 0.08 --no-next`) dla spokojnej intonacji bez artefaktu/pauzy po „…pokazują kompromis”, zaktualizowano test w [`video-v2/tests/video.test.mjs`](video-v2/tests/video.test.mjs) pod napis końcowy `GoGdańsk - wyjdź w najlepszym momencie` i ponownie wyrenderowano [`gogdansk-szalwia-irek-yeOapf.mp4`](gogdansk-szalwia-irek-yeOapf.mp4) (`4485` klatek, `149.50 s`, `130496346` B).
- Zweryfikowano odsłuchem końcowy MP4 (`final_irek_intro.mp3`, `final_irek_warianty_kiedy.mp3` — przerwa `0.85 s`), klatkę `final_irek_outro.jpg` z napisem `GoGdańsk - wyjdź w najlepszym momencie`, `cd video-v2 && npm test` (`17/17`) oraz `make check`.

## 2026-11-15 — aktywna karta przechodzi na mikrofon

- **Co zrobiono:** `frontend/src/styles/{szalwia,krem,grafit}.css`: przy otwartym asystencie (`.planner--voice`) linki „Mapa” / „Moje trasy” tracą wyróżnienie aktywnej karty, a przycisk mikrofonu (`.voice-trigger[aria-expanded='true']`) dostaje je (zieleń CTA w Szałwii, krem w Kremie, pomarańcz w Grafitowym).
- **Sprawdzono:** w przeglądarce (dev) we wszystkich trzech stylach po otwarciu nakładki; `make check` zielony. Wdrożono na VPS (tylko `frontend-dist`).

## 2026-12-08 — nowy opis projektu (PL i EN)
- **Co:** `README.md` przebudowany, dodany `README.en.md` z przełącznikiem języka i zrzutem ekranu `docs/screenshot.jpg`; plan roboczy i notatki z jego przeglądu wyłączone z repozytorium.
- **Narzędzie:** Claude Code.
- **Decyzja i powód:** opis pokazuje aplikację jako projekt własny; asystenta głosowego w opisie nie ma, bo na serwerze jest wyłączony (kod zostaje).
- **Sprawdzono:** `curl .../api/v1/assistant` zwraca `enabled: false`; linki z README wskazują na istniejące pliki.

## 2026-12-08 — komunikat przy wyłączonym asystencie głosowym
- **Co:** komunikat nie zapowiada już działającego asystenta na serwerze demo; link do dema pojawia się tylko, gdy serwer poda `demo_url` (`ASSISTANT_DEMO_URL`); w `backend/.env.example` zmienna zakomentowana.
- **Narzędzie:** Claude Code.
- **Decyzja i powód:** na serwerze demo asystent jest wyłączony, więc stały link wprowadzał w błąd.
- **Sprawdzono:** `make check` zielony (backend 1071, frontend 224). Nie wdrożone na serwer.
