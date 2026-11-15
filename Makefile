# Jedyny punkt wejścia do pracy z projektem. `make help` pokazuje komendy.
BACKEND  := backend
FRONTEND := frontend
VENV     := $(BACKEND)/.venv
PY       := $(VENV)/bin/python
BIN      := $(VENV)/bin

.DEFAULT_GOAL := help
.PHONY: help setup setup-backend setup-frontend dev-api dev-web test test-backend test-frontend \
        coverage lint typecheck build format check data data-walk data-shapes

help: ## Lista komend
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-16s %s\n", $$1, $$2}'

setup: setup-backend setup-frontend ## Instaluje zależności backendu i frontendu

setup-backend: ## Tworzy .venv i instaluje backend z narzędziami deweloperskimi
	python3 -m venv $(VENV)
	$(BIN)/pip install --disable-pip-version-check -e "$(BACKEND)[dev]"

setup-frontend: ## Instaluje zależności frontendu
	cd $(FRONTEND) && npm ci

data: ## Pobiera GTFS ZTM i buduje bazę rozkładu (backend/data/timetable.sqlite)
	cd $(BACKEND) && .venv/bin/python -m app.cli.build_timetable --download

data-walk: ## Buduje graf pieszy z OpenStreetMap (backend/data/walk.sqlite; wymaga `make data`)
	cd $(BACKEND) && .venv/bin/python -m app.cli.build_walk

data-shapes: ## Buduje przebieg tras po ulicach z pobranego GTFS (backend/data/shapes.sqlite; wymaga `make data`)
	cd $(BACKEND) && .venv/bin/python -m app.cli.build_shapes

dev-api: ## Uruchamia API na http://localhost:8000 (dokumentacja: /docs)
	cd $(BACKEND) && .venv/bin/uvicorn app.main:app --reload --port 8000

dev-web: ## Uruchamia frontend na http://localhost:5173
	cd $(FRONTEND) && npm run dev

test: test-backend test-frontend ## Wszystkie testy

test-backend: ## Testy backendu
	cd $(BACKEND) && .venv/bin/pytest

test-frontend: ## Testy frontendu
	cd $(FRONTEND) && npm test

coverage: ## Testy z pokryciem (backend: próg 90%)
	cd $(BACKEND) && .venv/bin/pytest --cov --cov-report=term-missing
	cd $(FRONTEND) && npm run test:coverage

lint: ## Lint backendu (ruff) i frontendu (oxlint) + sprawdzenie formatowania
	cd $(BACKEND) && .venv/bin/ruff check . && .venv/bin/ruff format --check .
	cd $(FRONTEND) && npm run lint && npm run format:check

typecheck: ## Typy: mypy (backend) i tsc (frontend)
	cd $(BACKEND) && .venv/bin/mypy
	cd $(FRONTEND) && npm run typecheck

format: ## Formatuje kod
	cd $(BACKEND) && .venv/bin/ruff check --fix . && .venv/bin/ruff format .
	cd $(FRONTEND) && npm run format

build: ## Build produkcyjny frontendu (tsc + vite)
	cd $(FRONTEND) && npm run build

check: lint typecheck coverage build ## To samo co CI: lint, typy, testy z pokryciem, build
