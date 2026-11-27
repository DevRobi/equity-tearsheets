.PHONY: install dev dev-backend dev-frontend test ingest-forever build clean help

# Ports. The frontend's default API base (frontend/.env.local.example and the
# fallbacks in src/lib/api.ts / next.config.mjs) is 8001, so the backend must
# listen there unless you override both, e.g.
#   make dev BACKEND_PORT=8100 FRONTEND_PORT=3100
BACKEND_PORT ?= 8001
FRONTEND_PORT ?= 3000
API_BASE ?= http://127.0.0.1:$(BACKEND_PORT)

# Install dependencies for backend and frontend
install:
	cd backend && python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt -r requirements-dev.txt
	cd frontend && npm install

# Run both backend and frontend in parallel (ctrl-c stops both)
dev:
	@echo "Starting backend on :$(BACKEND_PORT) and frontend on :$(FRONTEND_PORT)..."
	@(cd backend && . .venv/bin/activate && uvicorn app.main:app --reload --port $(BACKEND_PORT)) & \
	 (cd frontend && API_BASE_URL=$(API_BASE) NEXT_PUBLIC_API_BASE=$(API_BASE) npx next dev -p $(FRONTEND_PORT)) & \
	 wait

dev-backend:
	cd backend && . .venv/bin/activate && uvicorn app.main:app --reload --port $(BACKEND_PORT)

dev-frontend:
	cd frontend && API_BASE_URL=$(API_BASE) NEXT_PUBLIC_API_BASE=$(API_BASE) npx next dev -p $(FRONTEND_PORT)

test:
	cd backend && .venv/bin/python -m pytest -q

ingest-forever:
	backend/scripts/ingest_fundamentals.sh --forever

build:
	cd frontend && npm run build

# Build artefacts only. Never touches backend/data (the ~1 GB fundamentals DB).
clean:
	rm -rf frontend/.next frontend/tsconfig.tsbuildinfo
	find backend -name __pycache__ -not -path "*/.venv/*" -prune -exec rm -rf {} +

help:
	@echo "make install        - install backend + frontend deps"
	@echo "make dev            - run backend (:$(BACKEND_PORT)) and frontend (:$(FRONTEND_PORT)) together"
	@echo "make dev-backend    - run only backend"
	@echo "make dev-frontend   - run only frontend"
	@echo "make test           - backend unit tests"
	@echo "make ingest-forever - continuously refresh all markets in provider order"
	@echo "make build          - production build of frontend"
	@echo "make clean          - remove build artefacts (keeps data/caches)"
