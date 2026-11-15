# Obraz do nocnych kontroli (kontekst budowania: katalog główny projektu, bez frontendu).
FROM python:3.14-slim
WORKDIR /app
COPY backend/pyproject.toml backend/pyproject.toml
COPY backend/app backend/app
RUN python -m venv backend/.venv \
 && backend/.venv/bin/pip install --no-cache-dir --disable-pip-version-check -e "backend[dev]"
COPY backend backend
COPY deploy deploy
ENV PROJECT=/app LOGS=/logs
CMD ["bash", "/app/deploy/nightly/run_nightly.sh"]
