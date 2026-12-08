# Wdrożenie GoGdańsk na VPS (jpvibes.pl/gogdansk)

Jeden kontener (`gogdansk_app`): API FastAPI + zbudowany frontend (`FRONTEND_DIST`), nasłuch `127.0.0.1:3004`, nginx
serwuje go pod `/gogdansk/` i usuwa prefiks (`proxy_pass http://127.0.0.1:3004/;`). Dane użytkownika (`app.sqlite`) leżą
w wolumenie `gogdansk_user`. Asystent AI (Vertex AI, ADR 0007) działa po wgraniu klucza konta usługi do `/opt/apps/gogdansk/secrets/sa-key.json`
(0600, właściciel 65534, poza repozytorium) i wpisaniu `GOOGLE_CLOUD_PROJECT=<projekt>` do `/opt/apps/gogdansk/.env`.
Bez klucza zwraca 503 `assistant_disabled`. Po pokazie usunąć klucz i `.env`.

1. Frontend: `cd frontend && VITE_API_URL=/gogdansk/api/v1 npx vite build --base=/gogdansk/ --outDir <katalog>/frontend-dist`.
2. Kontekst budowania: `Dockerfile`, `docker-compose.yml`, `backend/{pyproject.toml,app/}`, `frontend-dist/`, `data/` z trzema
   plikami (`timetable.sqlite`, `walk.sqlite`, `shapes.sqlite`; bez `.env`, `app.sqlite`, `osm/`, `gtfs.zip`).
3. Na serwerze: `/opt/apps/gogdansk`, `sudo docker compose up -d --build`, test `curl http://127.0.0.1:3004/api/v1/health`.
4. nginx: bloki `location = /gogdansk` (redirect) i `location ^~ /gogdansk/` w `sites-available/default`.
Rozkład GTFS jest ważny do daty w `/api/v1/meta`; odświeżenie: `make data data-shapes data-walk` lokalnie i ponowne wgranie `data/`.

Na VPS rozkład i trasy odświeża `gogdansk-refresh.timer` (codziennie ok. 04:20, skrypt i jednostki w
`~/ProjektyClaude/vps`) do `/opt/apps/gogdansk/data-live`. Przy pierwszym wdrożeniu przed `docker compose up`
uruchomić `sudo systemctl start gogdansk-refresh` (wymaga zbudowanego obrazu: `docker compose build`).
