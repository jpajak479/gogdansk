**Polski** · [English](README.en.md)

# GoGdańsk

Planer podróży komunikacją miejską w Gdańsku (autobusy i tramwaje ZTM). Zamiast listy „najbliższych odjazdów” pokazuje
kilka wariantów przejazdu, także z przesiadkami, i podpowiada, **kiedy wyjść**: odjazd „za minutę” bywa gorszy od
późniejszego, więc aplikacja potrafi powiedzieć „wyjdź 12 minut później, dojedziesz o tej samej porze”.

**[Działająca wersja](https://jpajak479.pl/gogdansk/)** · [Prezentacja wideo (ok. 2 min)](https://jpajak479.pl/gogdansk/film/gogdansk.mp4)

![Mapa i planer GoGdańsk](docs/screenshot.jpg)

## Funkcje
- **Mapa i planer „skąd → dokąd”:** cel to nazwa miejsca, ulica albo kliknięcie w mapę; wybrany wariant jest narysowany
  po ulicach (pieszo, autobus, tramwaj), z pojazdami na żywo.
- **Warianty przejazdu** (1–4, do 2 przesiadek) z etykietami „Najbliższy odjazd”, „Najwcześniej na miejscu”,
  „Najmniej przesiadek” i „Wyjdź później, dojedziesz tak samo”; punkt pośredni „Przez”.
- **Moje trasy:** zapisane trasy z godziną wyjścia i **własne reguły** („dolicz 10 min linii 122 rano”, „unikaj linii N1”).
- **Dane na żywo** z API ZTM przesuwają godziny o opóźnienia; bez nich aplikacja jasno pokazuje, że używa rozkładu.
- **Źródło każdego czasu** (rozkład, pomiar, szacunek, reguła użytkownika): prognoza nigdy nie udaje pomiaru.
- Najbliższe przystanki, trzy style wyglądu (Szałwia, Grafit, Krem), obsługa klawiatury.

## Technologie
**Backend:** Python, FastAPI, SQLModel, SQLite · **Frontend:** React 19, TypeScript, Vite, Leaflet ·
**Jakość:** pytest, Vitest, ruff, mypy `--strict`, oxlint, GitHub Actions · **Wdrożenie:** Docker, nginx

```mermaid
flowchart LR
    UI[React + TypeScript] -->|REST| API[FastAPI]
    API --> R[(Moje trasy<br/>SQLite)]
    API --> S[wyszukiwanie w oknie czasowym]
    S --> RAPTOR[RAPTOR]
    RAPTOR --> TT[(rozkład GTFS<br/>SQLite)]
    API --> L[nakładka live] --> ZTM[API ZTM Gdańsk]
```

- **Algorytm:** własna implementacja podstawowego RAPTOR, uruchamiana dla każdej minuty z odjazdami w oknie 45 min
  (okno rośnie do 4 h, gdy nic nie ma). Zostają połączenia niezdominowane pod względem godziny wyjścia, przyjazdu
  i liczby przesiadek ([ADR 0002](docs/adr/0002-raptor-i-jego-granice.md), [ADR 0003](docs/adr/0003-warianty-w-oknie-i-nakladka-live.md)).
- **Architektura:** warstwy `api → services → repositories`, integracje zewnętrzne w `clients`, RAPTOR bez operacji I/O.
- **API i ograniczenia:** [docs/API_I_OGRANICZENIA.md](docs/API_I_OGRANICZENIA.md).

## Uruchomienie
Wymagania: Linux lub macOS, `git`, `make`, Python 3.12+, Node.js 22.22+ (albo 24.15+), internet.

```bash
git clone https://github.com/jpajak479/gogdansk.git
cd gogdansk
make setup      # zależności
make data       # pobiera rozkład ZTM i buduje bazę
make dev-api    # terminal 1: http://localhost:8000/docs
make dev-web    # terminal 2: http://localhost:5173
```

Opcjonalnie `make data-shapes` (trasy pojazdów po ulicach) i `make data-walk` (dojście piesze po ulicach, ok. 30 min).
Rozkład ZTM jest publikowany na ok. dwa tygodnie; po wygaśnięciu powtórz `make data`.

## Testy
```bash
make test     # backend i frontend
make check    # lint, typy, testy z pokryciem i build, jak w CI
```
Backend: 1071 testów, pokrycie 99,7% (próg 90%). Frontend: 224 testy, ok. 98% linii. Algorytm jest porównywany
z wyszukiwaniem siłowym na 300 losowych rozkładach.

## Jak pracowałem z AI
Kod i testy powstawały z agentem AI (Claude Code). Ja ustalałem produkt, zakres i wygląd oraz zatwierdzałem kroki.
Wyniki sprawdzałem testami z wyrocznią (wyszukiwaniem siłowym), na prawdziwych plikach ZTM i niezależnymi przeglądami.
Szczegóły: [dziennik pracy](docs/DZIENNIK_PRACY.md), decyzje: [`docs/adr/`](docs/adr/).

## Autor i licencje
Autor: **Jan Pająk**. Kod: [MIT](LICENSE). Rozkład i dane na żywo: otwarte dane ZTM Gdańsk. Mapa, ulice i miejsca:
© współtwórcy OpenStreetMap (ODbL). Skill `modern-web-guidance`: Apache-2.0 (Google Chrome).
