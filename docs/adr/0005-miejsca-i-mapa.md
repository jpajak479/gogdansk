# ADR 0005: Miejsca zamiast przystanków i mapa jako pierwszy widok

Status: przyjęty (2026-11-13)

## Kontekst
Użytkownik nie myśli przystankami: chce jechać „stąd do Galerii Bałtyckiej”, a start to zwykle jego położenie.
Wymóg przystanku w polu wyszukiwania przerzucał na niego pracę, którą potrafi wykonać aplikacja. Algorytm już liczył
dojście pieszo do pobliskich przystanków (`/journeys` przyjmuje współrzędne), więc brakowało nazw miejsc i mapy.

## Decyzja
1. **Geokodowanie po stronie backendu** (`app/clients/geocoder.py`, `GET /places/search`, `/places/reverse`): Photon
   (OpenStreetMap), zawężony do obszaru Trójmiasta i z punktem odniesienia w centrum Gdańska. Zapytania idą przez
   backend, więc serwis zewnętrzny nie widzi przeglądarki ani lokalizacji użytkownika; wyniki są w krótkim cache.
   Przystanki OSM są odfiltrowane, bo przystanki ZTM mają własne wyniki z rozkładu (wyższa jakość, te same nazwy).
2. **Geokoder jest dodatkiem**: gdy nie działa, `places/search` zwraca same przystanki i `geocoder_available: false`
   (tak samo jak przy danych na żywo: brak usługi zewnętrznej nie psuje rdzenia). Wyłączenie: `GEOCODER=0`.
3. **Kliknięcie w mapę** ustawia cel; nazwa dochodzi z `places/reverse`, a adres ma pierwszeństwo przed obiektem
   (najbliższy obiekt bywał przypadkowym skrótem). Bez nazwy zostaje „Wybrany punkt na mapie”.
4. **Mapa to Leaflet** (`MapView`), a cały stan trzyma strona (`MapPage`): komponent tylko rysuje. Wyszukiwanie ruszy
   samo po wyborze startu i celu; wybór wariantu rysuje go na mapie (dojścia nie mają współrzędnych w API, więc
   łączymy sąsiednie punkty: start → wsiadanie, wysiadanie → wsiadanie, wysiadanie → cel).
5. **Pojazdy**: dla linii wybranego wariantu (do 10) albo wszystkie w widocznym obszarze (`/vehicles` przyjmuje obszar,
   limit 800). Odświeżanie co 5 s tylko przy widocznej karcie. Przystanki rysujemy dopiero od zoomu 15.
6. **Lokalizacja**: pytamy raz przy starcie; odmowa nie jest błędem. Poza obszarem ZTM nie przesuwamy mapy i
   pokazujemy komunikat.

## Konsekwencje
- Zależność od publicznego serwisu (Photon) dla nazw miejsc; w produkcji należałoby go hostować lub użyć płatnego.
- Kafelki z tile.openstreetmap.org są w porządku do rozwoju i demonstracji, nie do ruchu produkcyjnego.
- Dojście pieszo jest nadal szacunkiem w linii prostej, więc cel „na drugim brzegu kanału” może mieć zbyt optymistyczny czas.
