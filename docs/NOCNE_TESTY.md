# Nocne testy na VPS

Cel: sprawdzić to, czego nie da się uczciwie sprawdzić w kilka sekund na laptopie. Nic z tego nie jest
wymagane do uruchomienia aplikacji; to dodatkowa kontrola jakości.

| Kontrola | Co robi | Co wykrywa |
|---|---|---|
| `oracle` | 20 000 losowych rozkładów, RAPTOR kontra wyszukiwanie siłowe (inny zakres ziaren każdej nocy) | błędy algorytmu, których 300 stałych przypadków z `make test` nie złapie |
| `journeys` | 20 000 losowych zapytań na prawdziwym rozkładzie ZTM, w całym zakresie dni | naruszenia niezmienników wyniku (przesiadka bez zapasu, przyjazd przed wyjściem, duplikaty), wyjątki, czasy odpowiedzi (p50/p95/max) |
| `live` | ok. 7 godzin: co 30 s pobiera pozycje pojazdów i odjazdy z prawdziwego API ZTM | zmianę formatu API, czas w złej strefie, absurdalne opóźnienia, przerwy w dostępności |
| `geocode` | 8 znanych miejsc w Gdańsku (Galeria Bałtycka, Dworzec Główny…) | że podpowiedzi miejsc nadal wskazują właściwe miejsce |
| `tests` | pełny zestaw testów po świeżym imporcie GTFS | regresje na nowych danych |

Kod wyjścia jest niezerowy, jeśli którakolwiek kontrola znajdzie problem. Szczegóły są w plikach
`*.jsonl` (jeden wiersz = jedno naruszenie), a plik `SUMMARY` zawiera kod wyjścia każdej kontroli.

## Uruchomienie na VPS

Projekt nie jest jeszcze w repozytorium, więc wgrywamy go przez `rsync` (bez ciężkich i prywatnych plików):

```bash
rsync -a --delete --exclude node_modules --exclude .venv --exclude 'backend/data' \
  --exclude 'frontend/dist' --exclude '*.zip' --exclude '.env' \
  ./ UŻYTKOWNIK@SERWER:trasa-gdansk/
```

Na serwerze (jednorazowo) włączamy timer użytkownika (bez roota):

```bash
mkdir -p ~/.config/systemd/user ~/trasa-nightly
cp ~/trasa-gdansk/deploy/nightly/trasa-nightly.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now trasa-nightly.timer
loginctl enable-linger "$USER"        # timer działa także po wylogowaniu
```

Próba od razu (bez czekania do 23:30), z krótszym czasem kontroli `live`:

```bash
LIVE_MINUTES=5 ~/trasa-gdansk/deploy/nightly/run_nightly.sh
```

Rano wynik: `cat ~/trasa-nightly/logs/$(date +%F)/SUMMARY`.

## Uwagi

- Kontrola `geocode` używa publicznego serwisu Photon i robi 8 zapytań raz na dobę; nie zwiększaj tego.
- `live` odpytuje otwarte API ZTM co 30 s, czyli nie obciąża go bardziej niż jedna otwarta karta z mapą.
- Baza rozkładu jest budowana od nowa każdej nocy, więc test sprawdza też, że świeży GTFS się importuje.
