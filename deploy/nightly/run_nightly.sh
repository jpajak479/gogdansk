#!/usr/bin/env bash
# Nocne kontrole jakości (VPS). Uruchamiane przez systemd timer albo ręcznie: ./run_nightly.sh
# Wymaga: python3 >= 3.12, katalog projektu (rsync, bez .venv/node_modules/danych) w $PROJECT.
# Wynik: $LOGS/<data>/*.log i *.jsonl oraz plik SUMMARY (kod wyjścia każdej kontroli); kod wyjścia 1, jeśli cokolwiek padło.
set -uo pipefail

PROJECT="${PROJECT:-$HOME/trasa-gdansk}"
LOGS="${LOGS:-$HOME/trasa-nightly/logs}"
DAY="$(date +%F)"
OUT="$LOGS/$DAY"
SEED_START=$(( $(date +%s) / 86400 * 1000 ))   # inne losowe rozkłady każdej nocy
LIVE_MINUTES="${LIVE_MINUTES:-420}"            # ok. 7 godzin ciągłego sprawdzania API ZTM
ORACLE_COUNT="${ORACLE_COUNT:-20000}"          # liczba losowych rozkładów w teście z oraklem
JOURNEYS_COUNT="${JOURNEYS_COUNT:-20000}"      # liczba losowych zapytań na prawdziwym rozkładzie

mkdir -p "$OUT"
cd "$PROJECT/backend" || exit 2

if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv && .venv/bin/pip install --quiet --disable-pip-version-check -e ".[dev]"
fi

# Świeży rozkład (GTFS z ZTM) — bez niego kontrole byłyby robione na starych danych.
.venv/bin/python -m app.cli.build_timetable --download > "$OUT/build.log" 2>&1 || { echo "build=FAIL" > "$OUT/SUMMARY"; exit 1; }

: > "$OUT/SUMMARY"
run() {  # run <nazwa> <polecenie...>
  local name="$1"; shift
  "$@" > "$OUT/$name.log" 2>&1
  echo "$name=$?" >> "$OUT/SUMMARY"
}

# 1) Prawdziwe API ZTM przez całą noc, w tle (czeka głównie na sieć).
run live .venv/bin/python -m app.cli.nightly live --minutes "$LIVE_MINUTES" --interval 30 --out "$OUT/live.jsonl" &
LIVE_PID=$!

# 2) Algorytm kontra wyszukiwanie siłowe na 20 tys. losowych rozkładów (inny zakres każdej nocy).
ORACLE_SEEDS="$ORACLE_COUNT" ORACLE_SEED_START="$SEED_START" run oracle \
  .venv/bin/pytest -q -p no:cacheprovider --no-cov tests/test_raptor_oracle.py

# 3) Losowe zapytania na prawdziwym rozkładzie: niezmienniki wyniku i czasy odpowiedzi.
run journeys .venv/bin/python -m app.cli.nightly journeys --count "$JOURNEYS_COUNT" --out "$OUT/journeys.jsonl"

# 4) Pełny zestaw testów i geokoder (publiczny serwis, jedno zapytanie na sekundę).
run tests .venv/bin/pytest -q -p no:cacheprovider
run geocode .venv/bin/python -m app.cli.nightly geocode --out "$OUT/geocode.jsonl"

wait "$LIVE_PID"
cat "$OUT/SUMMARY"
! grep -qv '=0$' "$OUT/SUMMARY"
