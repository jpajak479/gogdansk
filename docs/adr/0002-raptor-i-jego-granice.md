# ADR 0002: Podstawowy RAPTOR i jego granice

Status: przyjęty (2026-11-13)

## Kontekst
Planer ma znajdować połączenia z przesiadkami w rozkładzie ZTM Gdańsk (ok. 1600 przystanków, ok. 18 000 kursów
dziennie). Potrzebujemy algorytmu, który jest szybki, zrozumiały i da się go zweryfikować.

## Decyzja
Implementujemy podstawowy RAPTOR (Delling, Pajor, Werneck 2012), `app/services/raptor.py`:
rundy = liczba przejazdów, kryteria = czas przyjazdu i liczba przejazdów. Algorytm jest czystą funkcją
na strukturach w pamięci (`app/services/timetable.py`), bez dostępu do bazy i sieci.

Nie deklarujemy nic ponad to, co zrobione:
- nie ma wersji profilowej/zakresowej; „okno czasowe” będzie osobną warstwą, która uruchamia algorytm dla kilku godzin;
- nie ma kryteriów poza czasem przyjazdu i liczbą przejazdów (kary reguł użytkownika dojdą w warstwie wyżej);
- pieszo idziemy najwyżej jeden raz po przejeździe, a punkty startu i celu muszą zawierać wszystkie pobliskie
  przystanki (wywołujący liczy odległość do każdego z nich), bo dojścia nie są przechodnio domknięte;
- zakładamy, że kursy jednego wzorca się nie wyprzedzają (klasyczne założenie RAPTOR);
- bufor przesiadki to 2 minuty, doliczany do każdego wsiadania po pierwszym przejeździe (także po dojściu pieszo).

## Jak weryfikujemy
- Testy scenariuszowe (przesiadka na granicy bufora, kursy po północy, wyłączone wsiadanie/wysiadanie, pętle).
- Test z oraklem siłowym: 300 losowych rozkładów, etykiety algorytmu muszą się zgadzać z naiwnym wyszukiwaniem
  „każdy kurs × każda para przystanków” w każdej rundzie, a zwrócone połączenia muszą być spójne i niezdominowane.
- Kontrola mutacyjna: celowe zepsucie algorytmu (bufor, wysiadanie, wybór kursu, warunek poprawy) powodowało
  nieudane testy.

## Konsekwencje
Wyniki są poprawne w granicach powyższych założeń i opisane w README jako ograniczenia, a nie ukrywane.
