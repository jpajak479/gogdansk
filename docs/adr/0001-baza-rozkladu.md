# ADR 0001: Rozkład jazdy jako zbudowana baza SQLite

Status: przyjęty (2026-11-13)

## Kontekst
ZTM Gdańsk publikuje pełny rozkład w formacie GTFS (ok. 26 MB ZIP, 2,3 mln czasów przejazdu, ważny ok. 2 tygodnie).
Wyszukiwarka połączeń potrzebuje szybkiego dostępu do całego rozkładu naraz. Zadanie dopuszcza SQLite lub bazę w pamięci.

## Decyzja
Skrypt `make data` pobiera paczkę, czyta ją strumieniowo i buduje jeden plik `backend/data/timetable.sqlite`
(`app/services/gtfs_import.py`). Plik nie jest commitowany; powstaje na maszynie użytkownika.
- Czasy przechowujemy jako sekundy od północy dnia kursu (kursy po północy mają wartości > 86 400).
- Kalendarz pochodzi wyłącznie z `calendar_dates.txt` (ZTM nie publikuje `calendar.txt`); liczą się tylko dni dodane.
- Słupki grupujemy po nazwie bez numeru (`Wrzeszcz PKP 05` → `Wrzeszcz PKP`), a przejścia piesze (≤ 300 m)
  liczymy sami, bo `transfers.txt` nie istnieje.
- Z `trip_id` wyciągamy numer kursu i godzinę startu, żeby powiązać kursy z danymi na żywo.
- `pickup_type`/`drop_off_type` równe 1 oznaczają zakaz wsiadania/wysiadania; wartości 2 i 3 (na żądanie, ok. 395 tys. postojów w danych ZTM) traktujemy jako dozwolone.
- Import jest atomowy: błąd nie niszczy poprzedniej bazy.

## Konsekwencje
- Pierwsze uruchomienie wymaga `make data` (ok. 10 s, ~100 MB na dysku). Dane trzeba odświeżać po wygaśnięciu rozkładu.
- Baza rozkładu jest tylko do odczytu; dane użytkownika (trasy, reguły) trafią do osobnej bazy.
