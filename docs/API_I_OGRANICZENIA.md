# API, konfiguracja asystenta i ograniczenia

Szczegóły techniczne GoGdańsk (skrót jest w [README](../README.md)). Interaktywna dokumentacja API: `http://localhost:8000/docs` po `make dev-api`.

## API
Prefiks `/api/v1`. Trasy użytkownika są przypisane do przeglądarki przez nagłówek `X-Client-Id` (UUID generowany
przez frontend); to świadome uproszczenie zamiast logowania. Błędy mają jednolity kształt
`{"error": {"code": "...", "message": "..."}}` (kody 400, 404, 409, 422, 503, a `429` tylko dla asystenta; nieoczekiwany błąd to 500
`internal_error`, bez szczegółów technicznych w odpowiedzi, które trafiają do logu serwera).

| Metoda | Ścieżka | Opis |
|---|---|---|
| GET | `/health`, `/meta` | status i `timetable_available` (czy jest baza rozkładu); zakres ważności rozkładu |
| GET | `/places/search?q=` | podpowiedzi miejsc: obiekty i adresy (OpenStreetMap) oraz przystanki ZTM; `geocoder_available: false`, gdy działają tylko przystanki |
| GET | `/places/reverse?lat&lon` | nazwa miejsca w punkcie (po kliknięciu w mapę); 404, gdy brak |
| GET | `/stops/search?q=` | przystanki (grupy słupków) pasujące do tekstu |
| GET | `/stops/in-bounds?south&west&north&east&limit` | przystanki w widocznym obszarze mapy |
| GET | `/stops/nearby?lat&lon&radius&limit` | najbliższe słupki z liniami i najbliższymi odjazdami (z opóźnieniem na żywo); `live` mówi, czy dla słupka były dane na żywo |
| GET | `/stops/{id}/departures` | tablica odjazdów z jednego słupka |
| GET | `/vehicles?lines=122,6&south&west&north&east` | pozycje pojazdów (dane na żywo): wybranych linii i/lub z obszaru mapy; trzeba podać `lines` albo komplet obszaru; `kind` (`bus`/`tram`) z rozkładu albo `null`, gdy linii nie da się dopasować |
| GET | `/journeys?from_lat&from_lon&to_lat&to_lon&via_lat&via_lon&depart_at&window` | warianty przejazdu między punktami; `via_lat` i `via_lon` (oba albo żadne) to opcjonalny punkt pośredni |
| GET, POST | `/routes` | lista i dodanie zapisanej trasy (maks. 50 na klienta); trasa ma opcjonalne `via` (`label`, `lat`, `lon`) |
| GET, PUT, DELETE | `/routes/{id}` | odczyt, zmiana i usunięcie trasy |
| GET | `/routes/{id}/journeys?depart_at&window` | warianty dla zapisanej trasy (z Twoimi regułami) |
| GET, POST | `/routes/{id}/rules` | reguły użytkownika przy trasie (maks. 20) |
| PUT, DELETE | `/routes/{id}/rules/{rule_id}` | zmiana i usunięcie reguły |
| GET | `/assistant` | czy asystent działa (`enabled`: jest klucz Gemini) i opcjonalny `demo_url` |
| POST | `/assistant` | wypowiedź (`audio_base64` WAV albo `text`, opcjonalnie `here` i `previous`) → `kind`: `proposals` / `question` / `none` |

Odpowiedź `/journeys` zawiera też `live_note` (co z danych na żywo użyto), `rules_applied` (liczba reguł trasy, z którymi
liczono warianty; nie każda musi zmienić wynik) i `rules_note` (ostrzeżenie, gdy reguła „unikaj” nie dała się spełnić).
`/places/search` zwraca `geocoder_available: false`, gdy działa tylko wyszukiwanie przystanków.

Asystent: bez klucza `503 assistant_disabled`, awaria Gemini `503 assistant_unavailable`, złe nagranie `422 invalid_audio`,
brak nagrania i tekstu `422 empty_request`. Każda propozycja ma `summary` z czasami z planera (`source: scheduled`).

Punkt pośredni: błędy `422` to `incomplete_via` (podano tylko jedną współrzędną), `same_place` (C równe startowi lub
celowi) i `no_stops_near_via` (w okolicy C nie ma przystanków ZTM). Przy zapisie trasy `via` nie może mieć tych
samych współrzędnych co start lub cel. Istniejąca baza SQLite dostaje kolumny `via_*` automatycznie przy starcie.

Każdy czas w odpowiedzi ma źródło: `scheduled` (rozkład), `realtime` (pomiar z pojazdu), `estimated` (prognoza,
np. przyjazd przesunięty o opóźnienie) lub `user_rule` (czas skorygowany Twoją regułą). Dojście pieszo jest
zawsze oznaczone jako szacunek.


## Konfiguracja asystenta głosowego (opcjonalnie)
klucz Gemini nie jest w repozytorium. Utwórz go w Google AI Studio lub Google Cloud
(najlepiej osobny klucz dla tego projektu, ograniczony do Generative Language API), wpisz do `backend/.env`:
```bash
GEMINI_API_KEY=twój-klucz
# GEMINI_MODEL=gemini-2.5-flash   # domyślny; nazwy modeli Google się zmieniają
```
i uruchom API ponownie. Drugi wariant to Vertex AI rozliczany z konta Google Cloud: `GEMINI_BACKEND=vertex`,
`GEMINI_AUTH=gcloud`, `GOOGLE_CLOUD_PROJECT`, opcjonalnie `VERTEX_LOCATION` (domyślnie `global`), `GEMINI_MODEL` (zwykły klucz API nie działa z Vertex AI, więc token
OAuth bierzemy z `gcloud auth login`; konto potrzebuje roli „Użytkownik Vertex AI”). Na serwerze bez `gcloud`:
`GEMINI_AUTH=service_account` i `GOOGLE_APPLICATION_CREDENTIALS` (plik JSON klucza konta usługi z rolą „Użytkownik
Vertex AI”, trzymany poza repozytorium; token odnawia się sam, a podpis robi `openssl`). `GET /api/v1/assistant`
pokazuje, czy asystent jest włączony. Bez konfiguracji przycisk mikrofonu
wyjaśnia, jak ją dodać (opcjonalnie z linkiem do wersji online z `ASSISTANT_DEMO_URL`).
Każde zapytanie do asystenta to kilka płatnych wywołań modelu, więc ma limit: `ASSISTANT_RATE_PER_MINUTE` (domyślnie 6 na
klienta) i `ASSISTANT_DAILY_LIMIT` (domyślnie 300 na serwer na dobę); `0` wyłącza limit. Po przekroczeniu API
odpowiada `429 rate_limited` z liczbą sekund do ponowienia. Pozostałe endpointy nie mają limitów.
Rozkład ZTM jest publikowany na ok. dwa tygodnie; po jego wygaśnięciu uruchom `make data` ponownie (`/api/v1/meta`
pokazuje zakres dat).


## Założenia i ograniczenia
- **Zasięg**: tylko komunikacja ZTM Gdańsk (autobusy i tramwaje). Bez SKM, Gdyni i Sopotu.
- **Dojście pieszo** to szacunek, a nie nawigacja. Z grafem z OpenStreetMap (`make data-walk`) liczymy je po ulicach
  i ścieżkach (4,5 km/h, schody ×2, ścieżki w głębi kwartałów ×2, limit 15 min do przystanku); bez grafu albo poza
  jego zasięgiem: linia prosta z narzutem 1,25. Graf nie zna wzniesień, świateł ani remontów, a część ścieżek
  w głębi osiedli może być prywatna (jawnie prywatne pomijamy). Dojście rysujemy na mapie po ulicach (`path`, `method` w odcinku pieszym).
- **Korki**: ZTM nie udostępnia danych o ruchu drogowym. Opóźnienia autobusów są sygnałem pośrednim, a przyjazd
  po opóźnieniu to prognoza (opóźnienie pojazdu przeniesione na przyjazd), nie pomiar.
- **Algorytm**: podstawowy RAPTOR w oknie czasowym, nie wersja profilowa; kryteria to godzina wyjścia, przyjazd
  i liczba przesiadek; zakładamy, że kursy jednej linii się nie wyprzedzają i że przejścia piesze nie są
  przechodnie. Etykiety i ranking są liczone z rozkładu, a dane na żywo korygują godziny.
- **Punkt pośredni** to dwa wyszukiwania RAPTOR po sobie (A → C, potem C → B), a nie jedno zapytanie. Brak czasu
  pobytu w C; po wysiadaniu liczy się stały bufor 2 min. Gdy C leży blisko startu lub celu, do C (lub z C) idzie się
  pieszo, najwyżej 20 min. Drugi etap jest liczony od jednej godziny na wariant.
- **Dane na żywo** są dodatkiem: bez nich aplikacja działa na rozkładzie. Obejmują kursy w najbliższych ok. 1,5 h.
- **Nazwy miejsc i ulic** pochodzą z publicznego serwisu Photon (dane OpenStreetMap, ODbL). Serwis dostaje tylko wpisany
  tekst i środek Gdańska jako punkt odniesienia (bez identyfikatora ani lokalizacji użytkownika); gdy nie działa,
  podpowiedzi ograniczają się do przystanków. Kafelki mapy: tile.openstreetmap.org (do dev i demonstracji).
- **Asystent głosowy** zależy od zewnętrznego API (Google Gemini) i klucza. Do Google trafia nagranie (WAV 16 kHz,
  maks. 15 s) lub tekst, wyniki naszych narzędzi i lokalizacja, jeśli użytkownik ją udostępnił; nic nie jest wysyłane
  przed kliknięciem. Na darmowym limicie Google może używać zapytań do ulepszania usług. Model może źle usłyszeć nazwę
  albo wybrać inne miejsce niż zamierzone, dlatego pokazujemy „Usłyszałem: …” i propozycje do wyboru, a nie od razu
  trasę. Agent ma tylko narzędzia do odczytu i limit 6 kroków; godzin nie wymyśla, bo liczy je planer.
- **Konta**: brak logowania; trasy są przypisane do przeglądarki (identyfikator w `localStorage`).

