# Obraz produkcyjny: API + zbudowany frontend w jednym kontenerze (kontekst: katalog przygotowany przez deploy/gogdansk/README.md).
FROM python:3.13-slim
WORKDIR /app
# `openssl` podpisuje asercję konta usługi (asystent, ADR 0007); w obrazie slim go nie ma.
RUN apt-get update && apt-get install -y --no-install-recommends openssl && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY backend/pyproject.toml backend/pyproject.toml
COPY backend/app backend/app
RUN pip install --no-cache-dir --disable-pip-version-check ./backend
COPY frontend-dist frontend-dist
COPY data data
RUN mkdir /userdata && chown 65534 /userdata
USER 65534
ENV TIMETABLE_DB_PATH=/app/data/timetable.sqlite \
    WALK_DB_PATH=/app/data/walk.sqlite \
    SHAPES_DB_PATH=/app/data/shapes.sqlite \
    GOOGLE_APPLICATION_CREDENTIALS=/secrets/sa-key.json \
    FRONTEND_DIST=/app/frontend-dist \
    DATABASE_URL=sqlite:////userdata/app.sqlite
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--app-dir", "backend"]
