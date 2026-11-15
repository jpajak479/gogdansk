# ADR 0007: Asystent głosowy — agent AI (Gemini) z narzędziami planera

Status: przyjęty (2026-11-14)

## Kontekst
Użytkownik chce powiedzieć „jestem pod galerią, chcę nad morze” zamiast wpisywać dwa adresy. Taka wypowiedź jest
nieprecyzyjna: „galeria” to kilka miejsc, a „nad morze” to kilka plaż. Parser reguł nie rozumie takich zdań, a sam
model językowy zmyśla współrzędne i godziny. „Model AI” jest w zakresie P2 (`CLAUDE.md`). Wybrano Gemini, bo autor ma
kredyty Google Cloud, a Gemini przyjmuje nagranie głosu bezpośrednio (bez osobnego rozpoznawania mowy).

## Decyzja
1. **Agent z narzędziami** (`backend/app/services/assistant.py`): model dostaje nagranie lub tekst i narzędzia
   `search_places` (nasze `/places/search`), `plan_trip` (nasze `plan_journeys`) oraz dwa końcowe: `propose_trips`
   i `ask_user`. Sam decyduje, co sprawdzić; kończy propozycjami albo pytaniem doprecyzowującym.
2. **Model nie podaje liczb**: miejsca wskazuje identyfikatorami z wyników `search_places` (`p1`, `p2`, …, `here`),
   a godziny propozycji liczy planer (`summary` z `source: scheduled`). Nieznany identyfikator albo narzędzie wraca
   do modelu jako błąd, żeby mógł się poprawić; nie wykonuje się nic poza odczytem.
3. **Bezpieczeństwo**: narzędzia tylko czytają; limit 6 kroków; wypowiedź i wyniki narzędzi są danymi, nie
   poleceniami (instrukcja systemowa + walidacja po stronie serwera); żądania są bezstanowe (pytanie i poprzednia
   wypowiedź wracają w `previous`).
4. **Neutralny interfejs** `LlmClient` (`app/clients/llm.py`) i implementacja `GeminiClient` (`app/clients/gemini.py`,
   REST `generateContent`, `urllib`, bez nowych zależności, klucz w nagłówku `x-goog-api-key`). Odpowiedź modelu wraca
   do historii bez zmian (Gemini wymaga odesłania podpisów myśli). `toolConfig` w trybie `ANY` wymusza wywołanie
   funkcji, więc odpowiedź końcowa jest zawsze ustrukturyzowana.
5. **Nagranie**: `MediaRecorder` w przeglądarce (WebM/Ogg), przeliczenie do WAV 16 kHz mono w przeglądarce
   (`frontend/src/lib/wav.ts`), maks. 15 s. WAV, bo Gemini pewnie przyjmuje ten format.
6. **Dwa sposoby uwierzytelnienia** (`GEMINI_AUTH`): klucz z AI Studio (`api_key`) albo token OAuth z
   `gcloud auth print-access-token` w Vertex AI (`gcloud`, pamiętany 45 min), rozliczany z konta Google Cloud
   (kredyty wersji próbnej). Powód: AI Studio działało na osobnej przedpłacie (HTTP 402), a Vertex AI nie przyjmuje
   zwykłych kluczy API (HTTP 401; tryb ekspresowy wymaga osobnej rejestracji). Zasada organizacji blokowała klucze
   powiązane z kontem usługi dla Vertex AI, więc wybrano token OAuth.
   Na serwerze (VPS) nie ma `gcloud`, więc trzeci tryb `service_account` loguje się kluczem konta usługi
   (`app/clients/service_account.py`): asercja JWT RS256 podpisana przez `openssl`, wymieniana na token dostępu
   i odnawiana 5 minut przed wygaśnięciem. Bez nowych bibliotek; klucz prywatny trafia tylko do krótkotrwałego
   pliku tymczasowego (0600).
7. **Bez klucza**: `GET /assistant` zwraca `enabled: false`, `POST` 503 `assistant_disabled` z instrukcją, a przycisk
   mikrofonu ją pokazuje (opcjonalnie link `ASSISTANT_DEMO_URL`). Reszta aplikacji działa bez zmian.

## Konsekwencje
- Zależność od zewnętrznej usługi i kosztu zapytań; klucz trzymany tylko w `backend/.env` (poza repozytorium).
- Do Google trafia nagranie głosu i (gdy udostępniona) lokalizacja; opisane w README i przy przycisku.
- Model może źle usłyszeć nazwę: dlatego interfejs pokazuje „Usłyszałem: …” i propozycje do wyboru.
- Testy używają fałszywego modelu (`backend/tests/test_assistant.py`), więc nie sprawdzają jakości rozumienia mowy;
  tę trzeba ocenić ręcznie z prawdziwym kluczem.
- Nazwa modelu (`GEMINI_MODEL`, domyślnie `gemini-2.5-flash`) jest konfigurowalna, bo Google wycofuje starsze modele.
  W Vertex AI w projekcie testowym działał `gemini-3-flash-preview` (pozostałe sprawdzone nazwy zwracały 404).
- Zmierzone na żywo: pytanie „jestem pod Galerią Bałtycką, chcę nad morze” daje 3 propozycje (Jelitkowo, Brzeźno,
  Stogi) w ok. 18 s; to kilka wywołań modelu z narzędziami, więc odpowiedź nie jest natychmiastowa.
- Tryb `gcloud` jest przeznaczony do pracy lokalnej (wymaga zainstalowanego i zalogowanego `gcloud`); na VPS służy
  `service_account`. Klucz konta usługi jest długotrwałym sekretem: trzymać poza repozytorium, z uprawnieniami 0600,
  rola tylko „Użytkownik Vertex AI”, i usunąć klucz po zakończeniu pokazu (`gcloud iam service-accounts keys delete`).
- **Limit zapytań** (`app/services/rate_limit.py`): okno przesuwne w pamięci, 6 zapytań na klienta na minutę (po `X-Client-Id`, a bez nagłówka po adresie) i 300 na dobę dla całego serwera; po przekroczeniu `429 rate_limited`. Powód: aplikacja jest publiczna i bez logowania, a każde zapytanie to płatne wywołania modelu, więc bez limitu ktoś mógłby wyczerpać kredyty. Limit klienta można ominąć zmianą `X-Client-Id`, dlatego jest też sufit dobowy. Stan jest w pamięci procesu (restart go zeruje).
- Propozycje niosą `depart_in_minutes`, a interfejs ustawia planer na tę samą godzinę, żeby karty i wyniki nie rozjeżdżały się w czasie.

## Przyspieszenie odpowiedzi (2026-11-14)
- Pomiar na `gemini-3-flash-preview` (Vertex AI, tekst): zapytanie „z Dworca Głównego na Politechnikę” trwało 17 s, z czego ok. 12 s to 5 wywołań modelu w pętli (m.in. 5,6 s jednego kroku z „myśleniem”), reszta to narzędzia (ok. 0,3 s wyszukanie miejsca, ok. 1 s policzenie trasy).
- Zmiany: `generationConfig.thinkingConfig.thinkingLevel = "low"` dla modeli Gemini 3 (`GEMINI_THINKING_LEVEL`, domyślnie `low`; `minimal` nie dało dodatkowego zysku) oraz instrukcja: przy konkretnym starcie i celu od razu `propose_trips` (godziny i tak liczy planer), a `plan_trip` tylko do porównania kandydatów przy celu ogólnym.
- Wynik (4 zapytania): 5,6–7,0 s zamiast ok. 17 s (2 wywołania modelu zamiast 5). Mikrofon korzysta z tego samego wywołania (nagranie jest w pierwszym kroku), więc zysk jest podobny; pomiaru z nagraniem nie robiono.
- Poza zakresem: strumieniowanie odpowiedzi i równoległe liczenie tras (obliczenia w Pythonie, GIL).
