# ADR 0006: Punkt pośredni „Przez” (A → C → B)

Status: przyjęty (2026-11-14)

## Kontekst
Zapisana trasa „dom → praca” często ma w praktyce stały przystanek po drodze (zakupy, przedszkole). Planer znał tylko
dwa punkty. Funkcja wykracza poza pierwotny zakres P0/P1/P2, ale rozszerza „Moje trasy”, a nie dodaje nowego obszaru.

## Decyzja
1. **Dwa etapy RAPTOR** w `app/services/journey_search.py`: najpierw A → C dla każdej godziny gotowości w oknie,
   potem C → B od chwili przyjazdu do C (nie wcześniej niż 120 s po wysiadaniu). Odcinki łączy `_combine_via`,
   a wynik przechodzi przez ten sam filtr Pareto i etykiety co zwykłe warianty. Algorytm RAPTOR się nie zmienił.
2. **C blisko startu lub celu**: etap bez przejazdu nie istnieje w RAPTOR (wymaga min. jednego pojazdu), więc te
   przypadki są osobne: dojście pieszo A → C i dalej jazda, albo jazda do C i dojście pieszo do B. Limit dojścia
   `VIA_WALK_MAX_S` = 20 min. Dojście liczy się przez C, nie na skróty.
3. **API**: `via_lat` i `via_lon` w `/journeys` (oba albo żadne), pole `via` w trasie, migracja `ALTER TABLE` kolumn
   `via_label`, `via_lat`, `via_lon` przy starcie. Kody błędów: `incomplete_via`, `no_stops_near_via`, `same_place`.
4. **UI**: przycisk „+ Dodaj punkt pośredni”, pole „Przez”, pinezka `C` na mapie.

## Konsekwencje
- Brak czasu pobytu w C (np. 15 min na zakupy) i stały bufor; wariant z postojem wymagałby osobnego parametru.
- Drugi etap jest liczony od jednej godziny na wariant pierwszego etapu, więc koszt rośnie z liczbą wariantów
  w oknie; nie mierzono go jeszcze na pełnym rozkładzie.
- Opóźnienia na żywo nakładają się na gotowe warianty jak zwykle (ADR 0003), bez ponownego liczenia przesiadek.
- Test z oraklem siłowym nie obejmuje „Przez”; zachowanie pokrywają testy w `backend/tests/test_journey_search.py`.
