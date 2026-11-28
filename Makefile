SHELL := /bin/bash
DATA_REPO := https://github.com/Namainchick/arbio-bbh-2026.git

.PHONY: eval eval-live setup dev dev-api dev-web test smoke lint format openapi fetch-data demo build up deploy-api deploy-web

setup: ## Install API and web dependencies, create .env
	@test -f .env || cp .env.example .env
	cd api && uv sync --frozen
	cd web && pnpm install --frozen-lockfile

dev: ## Run API (:8000) and web (:3000) with reload
	$(MAKE) -j2 dev-api dev-web

dev-api:
	cd api && uv run uvicorn app.main:app --reload --port 8000

dev-web:
	cd web && pnpm dev

test: ## API tests + web typecheck
	cd api && uv run pytest
	cd web && pnpm typecheck

smoke: ## Read-only checks against a deployed API (API_BASE, defaults to Cloud Run)
	cd api && uv run python -m scripts.smoke

lint: ## ruff + eslint
	cd api && uv run ruff check . && uv run ruff format --check .
	cd web && pnpm lint

format:
	cd api && uv run ruff format . && uv run ruff check --fix .

openapi: ## Regenerate docs/openapi.json and web/src/lib/api-types.ts after a contract change
	cd api && uv run python -m scripts.dump_openapi
	cd web && pnpm gen:api

eval: ## Guest agent golden-set eval on recorded Gemini output (no network); fails under thresholds
	cd api && uv run python -m evals.run

eval-live: ## Same eval against real Gemini; re-records api/evals/recordings (needs GEMINI_API_KEY)
	cd api && uv run python -m evals.run --live

build:
	cd web && pnpm build

up: ## Run both services in Docker
	docker compose up --build

fetch-data: ## Clone the Arbio data pack into data/arbio (gitignored)
	@if [ -d data/arbio/.git ]; then git -C data/arbio pull --ff-only; \
	else mkdir -p data && git clone --depth 1 $(DATA_REPO) data/arbio; fi

demo: ## Reset ClickHouse and load the data pack; restart the API to reset the clock to Sat 10:00
	cd api && uv run python -m app.loader.load

deploy-api: ## Deploy the API to Cloud Run (needs GCP_PROJECT; secrets go to Secret Manager)
	scripts/deploy-api.sh

deploy-web: ## Deploy the web app to Cloud Run (needs GCP_PROJECT; API URL is read from Cloud Run)
	scripts/deploy-web.sh
