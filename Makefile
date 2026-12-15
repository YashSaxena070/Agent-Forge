.PHONY: setup up down logs test test-engine test-frontend test-backend dev-infra e2e e2e-full

setup:            ## create .env with generated secrets
	./scripts/setup.sh

up:               ## build and start the whole stack
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

dev-infra:        ## only PostgreSQL, for running services from your IDE
	docker compose -f docker-compose.dev.yml up -d

test: test-engine test-frontend test-backend

test-engine:
	cd agent-engine && python -m pytest -q

test-frontend:
	cd frontend && npm run lint && npm run typecheck

test-backend:
	cd backend && ./mvnw -B verify

e2e:              ## system tests against the running stack (make up first); no LLM calls
	cd e2e && python -m pytest -q -p no:cacheprovider

e2e-full:         ## also builds and deploys one real app with the LLM from .env (spends quota, ~10 min)
	cd e2e && E2E_REAL_RUN=1 python -m pytest -q -p no:cacheprovider -s -k full_run
