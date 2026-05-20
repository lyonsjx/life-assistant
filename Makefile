SHELL := /usr/bin/env bash

.PHONY: setup dev stop status health doctor mobile-url backend frontend test build smoke check-ports check-deps

setup:
	./scripts/setup-env.sh

dev:
	./scripts/dev-start.sh

stop:
	./scripts/dev-stop.sh

status:
	./scripts/dev-status.sh

health:
	./scripts/dev-health.sh

doctor:
	./scripts/doctor.sh

mobile-url:
	./scripts/mobile-url.sh

backend:
	cd backend && source .venv/bin/activate && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

frontend:
	cd frontend && npm run dev -- --host 0.0.0.0 --port 5173

test:
	cd backend && source .venv/bin/activate && pytest -q

build:
	cd frontend && npm run build

smoke:
	cd frontend && npm run test:smoke

check-ports:
	./scripts/check-ports.sh

check-deps:
	./scripts/check-deps.sh
