# ADR 0004: Reguły użytkownika przez przekształcenie rozkładu

Status: przyjęty (2026-11-13)

## Kontekst
Mieszkańcy wiedzą rzeczy, których nie ma w rozkładzie („linia 122 rano stoi w korku”, „tej linii unikam”). Aplikacja ma to
uwzględniać i jasno pokazywać, że czas pochodzi z reguły użytkownika (`user_rule`), a nie z pomiaru.

## Decyzja
Reguły (`penalty`, `avoid`, `prefer`) należą do zapisanej trasy; mają linię, opcjonalnie okno godzin i dni tygodnia.
Nanosimy je **przed wyszukiwaniem**, na rozkładzie (`RuleSet.timetable`), a nie na wynik:
- `penalty`: przyjazdy kursów tej linii są późniejsze o karę (odjazdy bez zmian). Dzięki temu RAPTOR sam wybiera
  alternatywy, a przesiadki po karze są liczone dokładnie. (Post-factum korekta nie wystarcza: RAPTOR zwraca tylko
  najwcześniejszy przyjazd na liczbę przejazdów, więc wolniejsza alternatywa nigdy by się nie pojawiła.)
- `avoid`: kursy linii są wyłączone. Gdy bez nich nie ma połączeń, wracamy do rozkładu z samymi karami i ostrzegamy.
- `prefer`: bonus tylko do kolejności i etykiety „najwcześniej”; czasy pozostają prawdziwe. Reguła nie wymusza linii,
  której RAPTOR nie znalazł.

Reguła obowiązuje dla kursu, jeśli działa o godzinie jego pierwszego odjazdu (przybliżenie; okno może przechodzić przez północ).

## Konsekwencje
- Etykiety i wariant bazowy liczą się już po regułach (np. po karze wolniejsza linia może być „najwcześniej”).
- Odcinek z karą ma `rule_minutes`, `arrival_source = user_rule`, a wariant `notes` i wyjaśnienie.
- Rozkład po regułach jest budowany na zapytanie (bez cache): koszt rzędu dziesiątek milisekund.
