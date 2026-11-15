# GoGdańsk — Wideo promocyjne (Szałwia / Three.js)

Deterministyczny generator wideo `1920x1080 @ 30 fps` prezentujący funkcje planera komunikacji miejskiej **GoGdańsk** (ZTM Gdańsk) w stylu **Szałwia**. Cała mapa 3D bazuje na prawdziwej geometrii z backendu projektu (`osm/tile_*.json`, `timetable.sqlite`, `shapes.sqlite`, `walk.sqlite`).

## Struktura

- [`script.json`](script.json) — scenariusz 14 scen (kicker, tytuł, kwestie lektora/napisów, minimalny czas).
- [`timeline.mjs`](timeline.mjs) — wylicza deterministyczną oś czasu oraz dzieli napisy na kwestie; automatycznie dopasowuje długości scen do nagrań z `audio/*.mp3` lub działa w trybie cichych napisów.
- [`tts.mjs`](tts.mjs) — opcjonalny generator narracji w ElevenLabs (`eleven_multilingual_v2`, `language_code: "pl"`) z cache SHA-1 (`audio/.cache.json`).
- [`scripts/extract_gdansk_data.py`](scripts/extract_gdansk_data.py) — ekstraktor prawdziwych ulic, ścieżek pieszych OSM, przystanków ZTM, linii brzegowej Zatoki Gdańskiej i kształtów tras GTFS do `data/gdansk.json`.
- [`src/`](src/main.js) — scena Three.js ([`world.js`](src/world.js)), kamera splajnowa z zoomami i przelotami ([`camera.js`](src/camera.js)), reżyseria 14 scen ([`scenes.js`](src/scenes.js)) oraz warstwy HUD w stylu Szałwia ([`style.css`](src/style.css)).
- [`render.mjs`](render.mjs) — deterministyczny renderer klatka-po-klatce w headless Chromium + `ffmpeg`.
- [`tests/video.test.mjs`](tests/video.test.mjs) — testy jednostkowe osi czasu, podziału napisów, schematu scenariusza i kamery.

## Komendy

Uruchamiaj z katalogu `video-v2/`:

```bash
npm install
npm run extract   # generuje data/gdansk.json z bazy backendu
npm test          # testy jednostkowe timeline, script.json i camera.js
npm run stills    # stopklatki weryfikacyjne w out/stills/*.png
npm run preview   # szybki podgląd (co 10 klatka)
npm run render    # pełny render 1920x1080 do out/gogdansk-szalwia.mp4
```

### Wersja z głosem ElevenLabs (opcjonalna)

Skopiuj `.env.example` do `.env`, uzupełnij `ELEVENLABS_API_KEY` (oraz opcjonalnie `ELEVENLABS_VOICE_ID`), a następnie uruchom:

```bash
npm run voice
npm run render
```

Brak klucza i plików w `audio/` jest obsługiwany automatycznie — wideo powstaje z dopracowanymi napisami bez ścieżki lektora.

### Przerwy w lektorze (2026-11-15)

`trim.mjs` przycina ciszę na początku i końcu każdego `audio/<scena>.mp3` (granice z alignmentu, oryginały w `audio/untrimmed/`) i przesuwa znaczniki napisów; `tts.mjs` robi to automatycznie po wygenerowaniu sceny. Odstępy między scenami wynikają teraz tylko z `LEAD` (0,3 s) i `TAIL` (0,5 s) w `timeline.mjs`. Ręcznie dla istniejących nagrań: `node trim.mjs`.

### Prawdziwa makieta Gdańska (OSM, 2026-11-15)

Zamiast losowej zabudowy makieta używa `data/buildings.json` (poza gitem): ok. 26 tys. obrysów budynków z OpenStreetMap (wysokość z `building:levels`/`height`, przewyższenie ×2), prawdziwe wody (Motława, Ołowianka, Martwa Wisła) oraz obrysy charakterystycznych obiektów. Modele obiektów i podpisy mijanych miejsc są w [`src/city.js`](src/city.js); bez pliku działa dawna zabudowa proceduralna. Odtworzenie danych (dane © współtwórcy OpenStreetMap, ODbL):

```bash
D=/tmp/osm_gdansk
python3 -I scripts/osm_fetch_landmarks.py $D/landmarks.json
python3 -I scripts/osm_fetch_buildings.py $D/tiles
scripts/osm_fetch_water.sh $D
python3 -I scripts/osm_build_city.py $D data/buildings.json
```
