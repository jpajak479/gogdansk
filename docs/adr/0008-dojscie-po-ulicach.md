# ADR 0008: Dojście pieszo po ulicach (OpenStreetMap) zamiast linii prostej

Status: wdrożony w całości 2026-11-14 (etapy 1–4), decyzje Jana w sekcji „Decyzje”
Prototyp: `docs/prototypy/dojscie-kod/` (kod) oraz `docs/prototypy/dojscie-po-ulicach.html` i `docs/prototypy/podworka.html` (mapy do oceny).

## Kontekst
Dziś dojście pieszo to „odległość w linii prostej × 1,25 przy 4,5 km/h” (`app/services/geo.py`: `walk_seconds`). Jest
używane w pięciu miejscach: wybór przystanków przy starcie, celu i punkcie „Przez” (`journey_search.stops_within`),
tabela przejść między przystankami (`gtfs_import` + `timetable`, tabela `footpaths` do 300 m w linii prostej),
„Przystanki w pobliżu” (`stop_board`), porównanie „idź pieszo” (`walk_only_seconds`) oraz rysowanie dojść na mapie
(prosta kreska). ADR 0005 już odnotowuje skutek: cel „na drugim brzegu kanału” dostaje zbyt optymistyczny czas.

Prototyp na prawdziwych danych (centrum Gdańska, 72,9 tys. dróg OSM, 845 przystanków) pokazał skalę błędu:
- mediana drogi po ulicach to **1,39×** linii prostej (model zakłada 1,25×); **24%** par przystanków ma drogę o ponad
  połowę dłuższą niż w modelu, a 185 par ponad 3× (np. Dworzec Główny 05→08: 98 m w linii prostej, **269 s** pieszo,
  model liczy 98 s; Bora-Komorowskiego 06→05: 87 m, 226 s);
- w ok. **40%** przypadków sieć ulic wskazuje inny najbliższy przystanek niż linia prosta;
- 0 z 1 721 tras krótszych niż linia prosta (sprawdzian poprawności przyklejania do ulic);
- koszt: 3 ms na jeden ograniczony Dijkstra (do 900 m), graf 200 tys. węzłów i 222 tys. odcinków.

## Decyzja
Dojścia liczymy po sieci dróg pieszych z OSM, **własnym kodem, bez nowych bibliotek i bez usług zewnętrznych w czasie
działania**. Algorytm RAPTOR się nie zmienia: dostaje inne sekundy dojścia (źródła, cele, przejścia).

1. **Dane (na etapie `make data`).** Nowy krok pobiera drogi z OSM (Overpass API) dla **całego obszaru przystanków ZTM
   Gdańsk z marginesem**. Obszar jest kilkakrotnie większy niż w prototypie (41 MB JSON), więc zapytanie dzielimy na kafelki
   (np. 2×2) i scalamy węzły, z ponawianiem i zapasowym serwerem, zapisuje surowy plik w `backend/data/` (poza
   repozytorium, jak GTFS) i buduje plik grafu `backend/data/walk.sqlite` (węzły, odcinki, klasy, flaga „wewnątrz
   kwartału”). Rozkład (`timetable.sqlite`) pozostaje osobno. Dane © współtwórcy OpenStreetMap (ODbL): atrybucja w README.
2. **Profil zachowawczy** (wynik prototypu, parametry jako stałe w jednym module):
   - przyjmujemy: ulice (`residential`, `living_street`, `unclassified`, `tertiary`, `secondary`, `primary` oraz `*_link`),
     chodniki i przejścia, `footway`, `pedestrian`, `path`, `steps`, `cycleway` tylko z `foot=yes/designated/permissive`,
     uliczki `service=alley` oraz `service` z jawnym `foot=yes`;
   - wykluczamy: `access=private/no/customers/delivery/permit/emergency/destination` (bez `foot=yes/designated/permissive`),
     `foot=no/private/use_sidepath`, `indoor=yes`, autostrady, `trunk`, `track` i `bridleway` (chyba że z `foot=yes/designated/permissive`), drogi `agricultural`/`forestry` (w wykluczeniach `access`), a także podjazdy i uliczki parkingowe
     (`service=driveway/parking_aisle`);
   - **schody** liczymy ×2 (wolniej); prędkość bez zmian (4,5 km/h), bez wzniesień i świateł;
   - **ścieżki „wewnątrz kwartału”** (`footway` bez opisu i `path` ponad 30 m od ulicy, chodnika, przejścia lub uliczki)
     mają **karę ×2** w koszcie. Zakazu nie stosujemy: test na 376 budynkach w głębi osiedli pokazał, że zakaz obcina
     dojście do przystanku z 85% do 57%, a kara ×2 zostawia 84% i zmniejsza trasy z ponad 50 m cudzych ścieżek z 23% do 10%
     (ponad 150 m: z 5% do 2%).
3. **Router** (`app/services/walk.py`, czysty moduł): przyklejanie punktu do najbliższego odcinka (maks. 80 m, z
   odległością dojścia do ulicy wliczoną w koszt), ograniczony Dijkstra z jednego punktu do wszystkich pobliskich
   przystanków naraz, rekonstrukcja ścieżki dla pokazywanych dojść. Reprezentacja **zwarta** (tablice `array`, format
   CSR), nie listy krotek: naiwny graf w listach Pythona zajął w prototypie ok. 324 MB, a dane po serializacji to
   tylko 12 MB. Cel: poniżej 80 MB w pamięci i poniżej 20 ms na jedno wyszukiwanie z punktu.
4. **Interfejs `Walker` z awaryjnym odwrotem:** `StreetWalker` (graf) i `StraightLineWalker` (dzisiejszy wzór). Brak
   `walk.sqlite`, nieudane przyklejenie punktu albo brak drogi dają szacunek z linii prostej dla danego dojścia,
   jawnie oznaczony. Dane dodatkowe nie psują rdzenia (zasada z ADR 0003 i 0005).
5. **Miejsca użycia:**
   - `stops_within`: kandydaci w linii prostej do ok. 1100 m, zostawiamy przystanki z czasem po sieci **do 15 min**
     (ok. 1,1 km; dziś 600 → 1200 m w linii prostej). Źródeł może być wtedy sporo, więc do RAPTOR przekazujemy najwyżej
     ok. 40 najbliższych po czasie sieci (limit do zmierzenia w etapie 2, razem z wpływem na czas wyszukiwania);
   - `footpaths` (budowane w `make data`): para przystanków wchodzi do tabeli, gdy droga po sieci ≤ ok. 500 m (kandydaci do
     300 m w linii prostej); kolumna `meters` zawiera długość po sieci, a model nie dolicza już narzutu 1,25. Zmiana
     znaczenia kolumny podnosi wersję schematu bazy (`meta`): stara baza bez grafu działa po staremu aż do `make data`;
   - `via` (dojście do C): ten sam router; `walk_only_seconds`: jedna droga A→B po sieci do 3 km, dalej szacunek;
   - `stop_board` („Przystanki w pobliżu”): czas dojścia po sieci (`nearby`: do 15 min, ok. 1,1 km), lista sortowana po czasie po ulicach.
6. **API i mapa:** odcinek pieszy w odpowiedzi dostaje `path` (lista punktów) i `method` (`streets` albo `straight_line`);
   `path` liczymy tylko dla wariantów, które idą do klienta (kilkanaście dróg na odpowiedź). Frontend rysuje kreskę po
   ulicach, a przy punkcie „Przez” kreska przechodzi przez pinezkę C (to zamyka odłożone B4 z audytu). Czasy nadal mają
   `estimated`, z opisem „szacunek po ulicach (OSM)”.

## Plan wdrożenia (kolejność, każdy etap kończy się zielonym `make check`)
1. **Dane i router** (backend, ok. 3 h): `make data` + budowa grafu, `walk.sqlite`, `walk.py` z CSR, testy na małym grafie.
2. **Integracja w wyszukiwaniu** (backend, ok. 2 h): `stops_within`, `footpaths`, `via`, `walk_only`, `stop_board`,
   odwrót do linii prostej, migracja wersji schematu. Pomiar opóźnienia całego zapytania i porównanie z prototypem.
3. **API i mapa** (backend + frontend, ok. 1,5 h): `path`, `method`, rysowanie; frontend dopiero po zakończeniu pracy
   agenta od designu, żeby uniknąć konfliktów.
4. **Dokumentacja** (ok. 1 h): README (ograniczenia, atrybucja ODbL), `CLAUDE.md`, dziennik, ocena na tym samym zestawie co prototyp.

## Testy (zachowanie, nie samo wykonanie linii)
- Syntetyczny graf: „rzeka” z jednym mostem (linia prosta kłamie, droga idzie mostem), podwórko z `access=private`
  (pomijane), schody (wolniej), ścieżka wewnątrz kwartału (kara, ale używana, gdy to jedyna droga), przyklejanie do
  środka odcinka, ten sam odcinek dla startu i celu, punkt poza zasięgiem ulic.
- Mały plik OSM jako fixture dla kroku budowy grafu (parsowanie tagów i filtrów, bez sieci).
- RAPTOR z przejściami po sieci (wynik różni się od wersji z linią prostą w znanym przypadku); istniejący test z oraklem
  siłowym pozostaje bez zmian, bo algorytm nie jest ruszany.
- Kontrakt API (`path`, `method`), odwrót przy braku `walk.sqlite`, wersja schematu bazy.
- Kryteria akceptacji na próbie z prototypu: 0 tras krótszych niż linia prosta, dojście do przystanku z budynków w głębi
  osiedli co najmniej 80%, trasy z ponad 50 m cudzych ścieżek najwyżej 10%, opóźnienie pojedynczego zapytania o trasę
  nie większe niż +100 ms, pamięć grafu poniżej 80 MB.

## Konsekwencje i ryzyka
- **Prywatne podwórka:** OSM nie mówi, czy ścieżka jest prawnie publiczna. Wykluczamy to, co jest jawnie prywatne, a
  resztę karzemy; zakazu nie stosujemy, bo odcina osiedla. W obejrzanych przypadkach trasy szły głównie przez parki i
  ścieżki własnego osiedla startu, ale to próbka (3 z 12 najgorszych przypadków oglądnąłem na mapie). Czas pozostaje
  **szacunkiem**, a nie nawigacją, i tak go opisujemy.
- **Luki i błędy w OSM**, brak wzniesień, świateł i remontów; ścieżki po osiedlach mogą być czasem za krótkie.
- **Overpass bywa niedostępny** (w prototypie raz 502): ponawianie, zapasowy serwer i zapis surowego pliku w cache; w
  czasie działania aplikacji sieć nie jest potrzebna.
- **Pamięć i czas wczytania:** patrz format zwarty; wczytanie grafu przy starcie mierzymy i raportujemy w dzienniku.
- **Zmiana wyników:** część czasów i wariantów się zmieni (to cel zmiany), więc testy zależne od `walk_seconds` trzeba
  przejrzeć, a nie tylko „naprawić”.
- **Zasięg:** obwiednia obejmuje obszar przystanków ZTM Gdańsk; poza nią działa odwrót do linii prostej.
- **Odrzucone alternatywy:** publiczny OSRM/ORS (lokalizacja użytkownika leci do obcej usługi, limity, awarie na pokazie),
  własny Valhalla/OSRM na VPS (kolejna usługa i pamięć obok innych aplikacji), pozostanie przy linii prostej (znany błąd).

## Decyzje (Jan, 2026-11-14)
1. **Obszar danych:** cały obszar ZTM Gdańsk (z marginesem). Skutek: większy plik, kafelkowane pobieranie i ostrzejszy próg
   pamięci grafu (format zwarty jest konieczny; do zmierzenia w etapie 1 na pełnych danych).
2. **Limit marszu:** **15 minut** (zamiast 10 z awaryjnym 15). Skutek: promień Dijkstry rośnie z ok. 750 do ok. 1100 m,
   więcej przystanków-źródeł i dłuższe wyszukiwanie; do zmierzenia, ewentualnie z ograniczeniem liczby źródeł.
   Przejścia między przystankami zostają przy ok. 500 m.
3. **Kara za ścieżki w kwartale:** brak odpowiedzi, więc przyjęto propozycję: ustawienie `WALK_INNER_PENALTY` (domyślnie 2,0),
   żeby można ją stroić przed pokazem; do zmiany, jeśli Jan woli stałą.

## Wykonanie etapu 2 (2026-11-14) i odstępstwa od planu
- `app/services/walker.py`: `StreetWalker` (`nearby`, `between`) i `street_footpaths`; `TimetableCatalog.walker()` wczytuje graf
  leniwie, a `warm_up` robi to w tle przy starcie aplikacji. Interfejs `Walker` to protokół; odwrót do linii prostej:
  `nearby` zwraca `None` (punkt poza siecią), a `_nearby` w `journey_search` wraca wtedy do promieni 600/1200 m.
- **Przejścia między przystankami** nie są budowane w `make data` (plan mówił o `gtfs_import` i wersji schematu), tylko
  przeliczane po ulicach raz, przy pierwszym wczytaniu rozkładu (ok. 1,1 s), z tych samych par (do 300 m w linii prostej).
  Powód: baza rozkładu nie zależy od grafu, nie trzeba podnosić wersji schematu ani przebudowywać jej po `make data-walk`.
  Para bez drogi do 500 m po ulicach znika (5 584 → 5 279 przejść).
- `stops_within` zostaje bez zmian (linia prosta); ulice wchodzą przez `_nearby`. Źródeł najwyżej 40 (najbliższe po czasie).
- `via` i `walk_only_seconds` liczą po ulicach (`between`, do 3 km kosztu równoważnego); `stop_board` używa `nearby` (15 min). Gdy oba końce są w sieci, ale droga jest dłuższa niż limit, `between` zwraca czas ponad limitem (dojście jest odrzucane), a nie zaniżony szacunek z linii prostej.
- **Pomiar** (4 zapytania na prawdziwych danych, 12 powtórzeń): mediana 370 → 445 ms (+75 ms, kryterium +100 ms), maks.
  434 → 532 ms; pierwsze zapytanie bez `warm_up` 3,2 s (graf 1,1 s + przejścia 1,1 s + rozkład).
- Nie zrobiono: `WalkLegOut.path`/`method` i rysowanie kreski (etap 3), oznaczenie w odpowiedzi, że dojście było szacunkiem.

## Wykonanie etapów 3–4 (2026-11-14)
- **API:** `WalkLegOut.path` (lista `[lat, lon]`, zaokrąglona do 5 miejsc, z punktami startu i końca na końcach) i `method`
  (`streets` | `straight_line`) wypełnia `journey_service._walk_geometry` dla każdego dojścia: start → przystanek,
  przesiadka, przystanek → cel, a przy „Przez” droga idzie przez pinezkę C, gdy czas odcinka pasuje do drogi przez C
  (zamyka B4 z audytu). Brak grafu lub brak drogi to prosta z `method: straight_line`.
- **Frontend:** `variantSegments` rysuje `leg.path` (zmiana tylko w `frontend/src/lib/mapGeometry.ts` i typie).
- **Ocena na próbie z prototypu** (400 budynków w głębi osiedli, 150 przy ulicy, ta sama pula co w prototypie, pełny graf
  obszaru ZTM): dojście do przystanku ≤ 750 m 84% (kryterium ≥ 80%); 0 tras krótszych niż linia prosta; trasy z > 50 m
  cudzych ścieżek 10% (kryterium ≤ 10%), > 150 m 2%; budynki przy ulicy 99% dojść i 1%. Bez kary: 85% dojść, ale 19%
  tras z > 50 m cudzych ścieżek. Pary przystanków z `footpaths`: mediana droga/linia 1,39, 9,4% z > 50 m.
- Kryteria akceptacji z sekcji „Testy” spełnione: opóźnienie +75 ms (limit +100), pamięć grafu ok. 27 MB (limit 80 MB).

## Poprawki po review (2026-11-14)
- `_nearby`: pusty wynik z grafu (punkt w sieci, nic w zasięgu 15 min) to `NoStopsNearbyError`, a do linii prostej wracamy tylko, gdy punkt leży poza siecią (`None`).
- `nearby`/`between`/`path` egzekwują limity także na końcowym odcinku; limit przejść między przystankami (500) dotyczy **kosztu równoważnego** (kara ×2 za ścieżki w kwartale, schody ×2), nie metrów fizycznych: 280 m ścieżką w kwartale kosztuje 560 i wypada.
- `StreetWalker.footpaths` (publiczne) zastąpiło sięganie do pól prywatnych; `_stop_snaps` pod blokadą i z limitem rozmiaru; graf i przejścia liczone pod osobnymi blokadami, nie pod `TimetableCatalog._lock`.
- `clip_shape` wybiera parę (wsiadanie ≤ wysiadanie) z najmniejszym błędem przyklejenia, więc pętle nie mylą kolejności; dwa przystanki przy tym samym wierzchołku dają fragment z tym wierzchołkiem, chyba że leżą wyraźnie w odwrotnej kolejności wzdłuż przebiegu (> 5 m wstecz przy tym samym wierzchołku → `None`).
- `stop_board` sortuje po czasie po ulicach i pomija przystanki poza 15 min nawet przy większym `radius`.
- Odcinek pieszy: `path` i `method` są w API, frontend rysuje `path`, a `VariantCard` wyświetla metodę (`szacunek po ulicach` vs `szacunek w linii prostej`).
- Zapis `walk.sqlite` i plików cache Overpass jest atomowy (`.tmp` + `replace`).
- Domknięto także izolację i niezawodność: `ShapeStore` trzyma jedno leniwe połączenie SQLite pod blokadą (zamykane przez `TimetableCatalog.close()` w `lifespan`), testy w `tests/test_walker.py` pokrywają także przypadek `cost is None`, wyjście poza 15 min na końcowym odcinku, czyszczenie pełnego cache `_stop_snaps`, integrację `plan_journeys(..., via=...)` z `StreetWalker` oraz współbieżny dostęp do `TimetableCatalog` i `ShapeStore`.
