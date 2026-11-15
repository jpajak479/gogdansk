# ADR 0003: Warianty w oknie czasowym i nakładka danych na żywo

Status: przyjęty (2026-11-13)

## Kontekst
Mieszkańcy wiedzą, że odjazd „zaraz” bywa gorszy od późniejszego. Pojedyncze uruchomienie RAPTOR odpowiada tylko
na „kiedy najwcześniej dojadę, jeśli wyjdę teraz”. Dodatkowo opóźnienia na żywo mogą zmienić kolejność kursów
tej samej linii, co łamie założenie RAPTOR o niewyprzedzaniu się kursów.

## Decyzja
1. **Okno czasowe** (`app/services/journey_search.py`): RAPTOR uruchamiamy dla `start` i dla każdej minuty,
   w której coś odjeżdża z okolicy punktu startu (okno 45 min, przy braku wyników powtarzane z oknem 2× i 4×).
   Połączenia zbieramy, a następnie zostawiamy niezdominowane względem (godzina wyjścia ↑, przyjazd ↓, przesiadki ↓).
2. **Wariant bazowy**: wyjście od razu i opcja o najwcześniejszym przyjeździe (przy remisie ta, która odjeżdża
   najwcześniej). Zawsze trafia na listę, nawet gdy jest zdominowany, bo względem niego pokazujemy etykietę
   „Wyjdź później, dojedziesz tak samo”. Nie scalamy wariantów po samym zestawie linii.
3. **Dane na żywo jako nakładka** (`app/services/live_overlay.py`): wyszukiwanie idzie po rozkładzie statycznym,
   a opóźnienia nakładamy na gotowe warianty. Odjazd z przystanku wsiadania ma źródło `realtime` (pomiar),
   przyjazd to ten sam rozkład przesunięty o to samo opóźnienie (`arrival_source = estimated`, prognoza).
   Przesiadka z zapasem poniżej minuty dostaje `transfer_at_risk`.
4. Kurs live dopasowujemy po (linia, numer kursu, dzień i godzina startu w czasie Warszawy). API ZTM podaje
   `scheduledTripStartTime` w UTC (litera „Z”), a GTFS ma czas lokalny.
5. Brak danych live, awaria lub odjazd dalej niż 1,5 h od „teraz” oznacza czasy rozkładowe z jasną notatką.

6. **Czas z rozkładu** liczymy wg konwencji GTFS: sekundy od „południa minus 12 h” dnia rozkładu (w dni zmiany
   czasu to nie jest północ ścienna). Wszystkie godziny odcinków są liczone względem dnia zapytania; `service_date`
   odcinka to tylko informacja, z którego dnia rozkładu pochodzi kurs (kursy po północy należą do dnia poprzedniego).
7. **Zerwana przesiadka**: po opóźnieniu zapas poniżej 0 s oznacza `transfer_missed`; wariant jest pomijany, o ile
   zostaje wykonalny, a w przeciwnym razie pokazany z ostrzeżeniem i niepolecany w banerze „Kiedy wyjść”.
8. **Kursy nocne**: `trip_id` kursu startującego po północy ma datę dnia rozkładu, a API live rzeczywistą datę startu;
   dopasowanie dopuszcza dzień następny dla startów przed 6:00.
9. Poszerzanie okna kończy się na 4 h (koszt pustych wyszukiwań jest ograniczony).

## Konsekwencje
- Kubełkowanie minutowe jest kompromisem: odjazd późniejszy o mniej niż minutę w tej samej minucie startowej może
  zostać pominięty, jeśli nie jest lepszy od wcześniejszego. Wpływ na wynik to najwyżej minuta.
- Etykiety i ranking wariantów liczą się z rozkładu, a nie z opóźnień (opisane w README jako ograniczenie).
- Opóźnienie pojazdu jest przenoszone na przyjazd bez modelu korków; to prognoza, a nie pomiar.
- Jedno wyszukiwanie to kilkadziesiąt uruchomień RAPTOR (ok. 0,6 s na prawdziwym rozkładzie); cache rozkładów
  dziennych i danych live (15 s) ogranicza koszt.
