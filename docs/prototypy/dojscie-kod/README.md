# Prototyp: dojście pieszo po ulicach (OSM) zamiast linii prostej

Kod jednorazowych eksperymentów (nie jest częścią aplikacji). Pliki danych (`osm.json`, 41 MB z Overpass API) nie są
w repozytorium. Skrypty zakładają katalog `data/` obok nich i lokalną bazę `backend/data/timetable.sqlite`.

- `fetch_osm.py` — pobiera drogi z Overpass API dla centrum Gdańska (54,33–54,43 N, 18,52–18,72 E).
- `walkgraph.py` — graf pieszy (profil zachowawczy), przyklejanie punktów do ulic, ograniczony Dijkstra, rekonstrukcja trasy,
  oznaczanie ścieżek „wewnątrz kwartału” (>30 m od ulicy).
- `experiment.py`, `experiment2.py`, `experiment3.py` — porównania z linią prostą, profile i kara za ścieżki wewnątrz kwartałów.
- `fetch_buildings.py`, `experiment4.py` — test podwórek: budynki w głębi osiedli → przystanki w trzech wariantach grafu.
- Mapy do oceny wizualnej (otwórz w przeglądarce): `../dojscie-po-ulicach.html`, `../podworka.html`.

Dane © współtwórcy OpenStreetMap (ODbL).
