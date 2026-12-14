COMPOSE ?= docker compose
API ?= http://127.0.0.1:8000

.PHONY: help up dev db-up down reset ps logs health token test migrate web-install web-dev web-build e2e-install e2e demo

help: ## Cetak daftar target
	@grep -E '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "%-14s %s\n", $$1, $$2}'

up: ## Build dan jalankan mode produksi (db + api)
	@$(COMPOSE) stop api-dev >/dev/null 2>&1 || true
	$(COMPOSE) up -d --build

dev: ## Backend reload lewat profile dev (db + api-dev)
	@$(COMPOSE) stop api >/dev/null 2>&1 || true
	$(COMPOSE) --profile dev up -d --build api-dev

db-up: ## Jalankan PostgreSQL saja lewat overlay host (127.0.0.1:${POSTGRES_PORT:-5433})
	$(COMPOSE) -f compose.yaml -f compose.host.yaml up -d db

down: ## Hentikan semua container, volume tetap
	$(COMPOSE) --profile dev down

reset: ## Hentikan dan hapus volume database
	$(COMPOSE) --profile dev down -v

ps: ## Status container
	$(COMPOSE) --profile dev ps

logs: ## Ikuti log semua service
	$(COMPOSE) --profile dev logs -f

health: ## Cek /healthz
	curl -fsS $(API)/healthz
	@echo

token: ## Cetak token fin-demo
	@curl -fsS -X POST $(API)/oauth/token -H 'Content-Type: application/json' \
		-d '{"client_id":"fin-demo","client_secret":"demo","grant_type":"client_credentials"}' \
		| sed -E 's/.*"access_token":"([^"]+)".*/\1/'

test: ## pytest di dalam Compose terhadap keuangan_test
	$(COMPOSE) --profile dev run --rm -T api-dev uv run pytest -q

migrate: ## Terapkan revisi Alembic
	$(COMPOSE) --profile dev run --rm -T api-dev uv run alembic upgrade head

web-install: ## npm ci untuk web/
	cd web && npm ci

web-dev: ## Vite dev server dengan proxy ke API
	cd web && npm run dev

web-build: ## Build web/dist di host
	cd web && npm run build

e2e-install: ## Pasang Chromium Playwright
	cd web && npx playwright install chromium

e2e: ## Test browser; API harus hidup
	cd web && npx playwright test

demo: ## Demo HTTP ke API yang berjalan
	uv run python examples/api_demo.py
