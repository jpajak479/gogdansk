# ADR 0009: Trasa pojazdu rysowana po ulicach (GTFS `shapes.txt`)

Status: wdrożony (2026-11-14)

## Kontekst
Odcinek przejazdu był rysowany liniami prostymi między przystankami (`leg.path`), więc na mapie autobus „jechał przez
budynki”. GTFS ZTM zawiera `shapes.txt` (1 471 kształtów w paczce z 14.11.2026) i `shape_id` w `trips.txt`, ale importer rozkładu ich nie używał.

## Decyzja
- Osobny plik `backend/data/shapes.sqlite` (`make data-shapes`, `app/cli/build_shapes.py`), budowany z już pobranej
  paczki `backend/data/gtfs.zip`, bez sieci i bez zmiany schematu `timetable.sqlite`. Tabele: `shapes` (punkty jako
  tablica `double`), `trip_shape` (kurs → kształt). 16,8 MB, poza repozytorium.
- `app/services/shapes.py`: `clip_shape` wycina fragment między przystankiem wsiadania i wysiadania (optymalna para w kolejności
  przejazdu, przy tym samym wierzchołku także z kontrolą kierunku wzdłuż stycznej), z dokładnymi przystankami na
  końcach; przystanek dalej niż 150 m od przebiegu lub odwrócona kolejność daje `None`. `ShapeStore` współdzieli jedno
  leniwe połączenie SQLite w trybie tylko do odczytu pod blokadą, zamykane przy zatrzymaniu aplikacji (`TimetableCatalog.close()`).
- `RideLegOut.shape` (lista `[lat, lon]`, zaokrąglona do 5 miejsc) wypełnia `journey_service`. Brak pliku, brak kształtu
  albo `None` z przycinania oznacza pustą listę, a frontend (`variantSegments`) rysuje po przystankach jak dotąd.
- Dane live i reguły nie zmieniają kształtu, bo dotyczy on tylko geometrii kursu.

## Ograniczenia
Kształt to przebieg zaplanowany przez ZTM, nie pozycja pojazdu; objazdy i remonty nie są w nim uwzględnione.
Dojścia pieszego ta zmiana nie dotyczy (to ADR 0008, etap 3).
