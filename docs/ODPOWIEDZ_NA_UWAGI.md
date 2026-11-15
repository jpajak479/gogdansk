# Odpowiedź na uwagi do koncepcji „Trasa Gdańsk”

Dotyczy dokumentu „Trasa Gdańsk – pytania i uwagi do doprecyzowania” (2026-11-13). Poniżej: gotowa wiadomość, tabela decyzji i odpowiedzi na pytania A–G.

## 1. Wiadomość (do wklejenia)

Dziękuję za uwagi, były trafne i zmieniłem plan. Najważniejsze:

1. **Zakres zwężam do jednego pełnego scenariusza (P0):** wybór przystanków → warianty (do 1 przesiadki, 2 przesiadki jako ustawienie pokryte tym samym kodem) → porównanie → zapisanie w „Moich trasach”. Reguły użytkownika, dane live, mapa i najbliższe przystanki wchodzą tylko po domknięciu P0 i testów, w tej kolejności.
2. **Algorytm opisuję dokładnie tak, jak jest zrobiony.** Implementuję podstawowy RAPTOR (rundy = liczba przejazdów, kryteria: czas przyjazdu i liczba przesiadek), uruchamiany dla kilku godzin odjazdu w oknie czasowym. Nie deklaruję wersji zakresowej ani wielokryterialnej. Poprawność sprawdzam testem porównującym wynik z wyszukiwaniem siłowym na małym rozkładzie.
3. **Dane sprawdziłem na prawdziwych plikach, zanim zaprojektowałem integrację.** GTFS ZTM Gdańsk jest ważny 13–27.11.2026, ma `stop_times`, `trips`, `routes`, `stops` i `calendar_dates`, ale nie ma `transfers.txt` ani `calendar.txt`. Powiązanie danych live z kursami GTFS działa przez (`routeId`, `tripId`, godzina startu), ale API oznacza czasy literą „Z” i trzeba je przeliczyć do czasu Warszawy; naiwne dopasowanie dało mi wynik błędny, więc zapisuję to jako test.
4. **Rozróżniam źródła informacji.** Każdy czas w odpowiedzi API ma pole `source`: `scheduled` (rozkład), `realtime` (pomiar z API ZTM), `estimated` (moja prognoza, np. przeniesienie opóźnienia na dalsze przystanki) albo `user_rule` (reguła użytkownika). W interfejsie są to osobne oznaczenia, a dojście jest opisane jako „szacowane”. Gdy danych live brakuje, aplikacja mówi, że pokazuje rozkład.
5. **Uproszczenie narzędzi.** Zostają: jeden `AGENTS.md`/`CLAUDE.md`, dwóch subagentów (testy, przegląd), dwie komendy, jedno CI, lint i uczciwy dziennik użycia AI. Rezygnuję z konfiguracji narzędzi, których nie używam (Cursor, Copilot), z docker-compose i z devcontainera.
6. **Testy:** na pierwszym miejscu zachowanie (algorytm, walidacja, kluczowe endpointy). Dla backendu zostawiam próg pokrycia 90%, bo logika jest czysta i łatwo testowalna; dla frontendu mierzę pokrycie, ale nie robię z niego bramki.
7. **Pytania A–G** — zamiast wysyłać je organizatorom (zadanie daje pełną swobodę wyboru, a termin jest krótki), przyjmuję założenia z sekcji 3 i opiszę je w README jako „Założenia i ograniczenia”.

## 2. Tabela decyzji

| # | Uwaga | Ocena | Decyzja |
|---|---|---|---|
| 2.1 | „Kiedy wyjść?” jako centralny scenariusz | Zgoda | Zostaje głównym elementem demo i nagrania |
| 2.2 | Zakres zbyt szeroki, jeden scenariusz do końca | Słuszna | Wprowadzam P0/P1/P2 (sekcja 4). Wyjątek: najbliższe przystanki z lokalizacji zostają w P1, bo to wprost wymaganie użytkownika i kosztuje niewiele (haversine) |
| 2.3 | Nie deklarować pełnego RAPTOR, jeśli to heurystyka | Słuszna | Podstawowy RAPTOR, opisany dokładnie. Pominięte: profil/zakres, optymalizacje, wielokryterialność. Test z oraklem siłowym. Zmiana nazw w dokumentach (`rRAPTOR` → „RAPTOR w oknie czasowym”) |
| 2.4 | Najpierw potwierdzić dane, live jako dodatek | Słuszna i już wykonane | GTFS pobrany i sprawdzony (statystyki w `CLAUDE.md`). Test powiązania live↔GTFS wykonany na jednym przystanku: działa po przeliczeniu strefy czasowej. Live opcjonalny, z jawnym trybem „tylko rozkład” |
| 2.5 | Szacowane vs mierzone, prognoza to nie pomiar | Słuszna, wcześniej niedoprecyzowane | Pole `source` w API i odznaki w UI. Propagacja opóźnień nazwana „prognozą”, nie wyświetlana jako pomiar |
| 2.6 | Nie mnożyć warstw | Częściowo | Router → service → repository tylko dla danych użytkownika (trasy, reguły). Rozkład i RAPTOR to czyste moduły bez „repozytorium”. Klient ZTM osobno (integracja zewnętrzna). Usuwam: docker-compose, devcontainer, tabelę `stop_group` jako osobną warstwę (grupowanie liczone przy budowie rozkładu) |
| 2.7a | Testy zachowania ważniejsze niż procent | Słuszna, z zastrzeżeniem | Próg 90% zostaje dla backendu (pewny, bo to czysta logika i API). Frontend: raport, cel ≥ 80%, bez bramki. Powód: wymuszanie procentu w UI zachęca do testów bez asercji |
| 2.7b | Subagenci, hooki i komendy mogą być nieproporcjonalne | Częściowo | Zostaje: `CLAUDE.md`, `AGENTS.md`, `.claude/settings.json`, 2 subagentów (`test-writer`, `code-reviewer`), komendy `/check` i `/log-step`, 1 hook (formatowanie). Odpada: `.cursor/rules`, `copilot-instructions.md`, pozostali subagenci, ADR zmniejszone do 3 krótkich |
| 3 (pytania A–G) | 30 pytań do organizatorów | Nie wysyłać | Większość ma odpowiedź w treści zadania (swoboda stosu, SQLite, README, GIF, AI opcjonalne). Termin to niedziela 23:59, odpowiedzi są mało prawdopodobne. Zamiast tego sekcja „Założenia” w README |
| 4 | P0/P1/P2 | Przyjęte z jedną zmianą | Patrz niżej |
| F | AI: szablon wystarczy? | Zgoda | Wyjaśnienia wariantów generowane deterministycznym szablonem (P1). Model AI tylko opcjonalnie (P2) |

## 3. Odpowiedzi na pytania A–G (przyjęte założenia)

- **A. Kryteria oceny:** z treści zadania wynika kolejność: architektura i organizacja, jakość kodu, projekt API, UX/UI, twist. Zakładam, że działający scenariusz i czytelne repo ważą więcej niż liczba funkcji. Mniejszy, w pełni działający zakres jest lepszy. Ocena na podstawie repozytorium i nagrania; na rozmowę przygotuję krótką notę „decyzje i kompromisy” w README.
- **B. Zakres:** Gdańsk (ZTM) wystarcza, ograniczenie opisane. Wyszukiwanie z maks. 1 przesiadką jako gwarantowany zakres, 2 przesiadki jako ustawienie bez gwarancji jakości. Pełny CRUD „Moich tras” jest wymaganiem zadania (CRUD) i zostaje w P0. Reguły użytkownika jako wyróżnik w P1. Mapa i lokalizacja jako dodatki (P1/P2).
- **C. Dane:** źródło wskazane w zbiorze „tristar” portalu ZTM (GTFS + API `ckan2.multimediagdansk.pl`). Dane live niewymagane do działania. Powiązanie z kursami: `routeId` + `tripId` + godzina startu przeliczona na czas Warszawy → `trip_id` GTFS (format `{routeId}{RRRRMMDD}{GGMM}_{tripId}_{routeId}-{serwis}`). Licencja: przed publikacją czytam regulamin ZTM i dodaję atrybucję w README i stopce.
- **D. Algorytm:** RAPTOR podstawowy jest wartościowy, jeśli opisany uczciwie i przetestowany. 0–1 przesiadka to gwarantowany zakres. Ważniejsza jest wiarygodność niż optymalność. „Kiedy wyjść” zostaje głównym wyróżnikiem.
- **E. Technologia:** Python + FastAPI (zgodnie z ofertą), React + TypeScript, SQLite wystarczy (rozkład budowany lokalnie skryptem). Uruchomienie z README, bez Dockera.
- **F. AI:** deterministyczne wyjaśnienia szablonem w MVP, model AI opcjonalnie na końcu. Pokazuję praktykę pracy z agentem: krótki `AGENTS.md`, dziennik i przykłady weryfikacji kodu.
- **G. Testy i dokumentacja:** testy zachowania kluczowych przypadków, backend z progiem 90%, podstawowe CI (lint, testy, build). README z diagramem, endpointami i ograniczeniami. GIF pokazuje głównie scenariusz użytkownika.

## 4. Zakres po uwagach

| Priorytet | Zakres |
|---|---|
| **P0** | Wybór przystanków (wyszukiwarka), wyszukiwanie z 0–1 przesiadką w oknie czasowym, porównanie 2–4 wariantów z etykietami („Najszybszy”, „Wyjdź później, dojedziesz tak samo”), „Moje trasy” (CRUD), API, SQLite, testy logiki i endpointów, README, GIF |
| **P1** | Oznaczenia źródła czasu (rozkład / live / prognoza), dane live z trybem „tylko rozkład”, reguły użytkownika (kara minut, unikanie linii), wyjaśnienie wariantu szablonem, najbliższe przystanki z lokalizacji |
| **P2** | Mapa z przebiegiem i pojazdami, druga przesiadka w interfejsie, model AI, dziennik rzeczywistych czasów |
