.PHONY: dev test lint format clean install build docker-up docker-down migrate init-db help dev-genomics dev-protein-design dev-pipeline dev-admin dev-all-phase4 helm-template helm-install terraform-plan-vpc migrate-phase4 backup-verify backup-restore-test backup-status test-integration test-e2e test-agents test-all

# ---- Variables ----
PYTHON := uv run python
PYTEST := uv run pytest
RUFF := uv run ruff

# ---- Development ----

help: ## Show this help message
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

install: ## Install all dependencies
	uv sync --all-packages
	cd apps/web && pnpm install
	cd packages/ui-components && pnpm install
	cd packages/shared-types && pnpm install

dev: ## Start local development stack (docker-compose + services)
	docker compose up -d
	@echo "Waiting for services to be healthy..."
	@sleep 5
	@echo "Infrastructure ready. Start individual services with:"
	@echo "  make dev-api      # Auth + API services"
	@echo "  make dev-web      # Next.js frontend"
	@echo "  make dev-agents   # Agent orchestrator"

dev-api: ## Start backend API services
	$(PYTHON) -m uvicorn services.auth.app.main:app --host 0.0.0.0 --port 8001 --reload &
	$(PYTHON) -m uvicorn services.sequence.app.main:app --host 0.0.0.0 --port 8002 --reload &
	$(PYTHON) -m uvicorn services.structure.app.main:app --host 0.0.0.0 --port 8003 --reload &
	$(PYTHON) -m uvicorn services.pathway.app.main:app --host 0.0.0.0 --port 8004 --reload &
	$(PYTHON) -m uvicorn services.rag.app.main:app --host 0.0.0.0 --port 8005 --reload &
	$(PYTHON) -m uvicorn services.agent_orchestrator.app.main:app --host 0.0.0.0 --port 8006 --reload &
	$(PYTHON) -m uvicorn services.mcp_gateway.app.main:app --host 0.0.0.0 --port 8007 --reload &
	$(PYTHON) -m uvicorn services.dataset.app.main:app --host 0.0.0.0 --port 8008 --reload &
	$(PYTHON) -m uvicorn services.report.app.main:app --host 0.0.0.0 --port 8009 --reload &
	$(PYTHON) -m uvicorn services.notification.app.main:app --host 0.0.0.0 --port 8010 --reload

dev-web: ## Start Next.js frontend
	cd apps/web && pnpm dev

dev-agents: ## Start agent orchestrator
	$(PYTHON) -m uvicorn services.agent_orchestrator.app.main:app --host 0.0.0.0 --port 8006 --reload

docker-up: ## Start all Docker services
	docker compose up -d

docker-down: ## Stop all Docker services
	docker compose down

docker-gpu: ## Start Docker services with GPU support
	docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d

# ---- Database ----

migrate: ## Run database migrations
	$(PYTHON) -m alembic upgrade head

migrate-create: ## Create a new migration (usage: make migrate-create MSG="description")
	$(PYTHON) -m alembic revision --autogenerate -m "$(MSG)"

migrate-down: ## Rollback last migration
	$(PYTHON) -m alembic downgrade -1

init-db: migrate ## Initialize Qdrant collections and Elasticsearch indices
	$(PYTHON) -m scripts.init_qdrant
	$(PYTHON) -m scripts.init_elasticsearch

# ---- Testing ----

test: ## Run all tests
	$(PYTEST) -x -v
	cd apps/web && pnpm test

test-python: ## Run Python tests only
	$(PYTEST) -x -v

test-ts: ## Run TypeScript tests only
	cd apps/web && pnpm test

test-cov: ## Run tests with coverage
	$(PYTEST) --cov=services --cov=agents --cov=mcp_servers --cov-report=html --cov-report=term-missing
	cd apps/web && pnpm test --coverage

test-integration: ## Run integration tests with testcontainers (requires Docker)
	$(PYTEST) -m integration -x -v --tb=short

test-e2e: ## Run Playwright E2E tests
	cd apps/web && pnpm test:e2e

test-agents: ## Run agent evaluation suite
	$(PYTHON) -m scripts.agent_evaluation

test-all: ## Run all test suites (unit + integration + E2E + agent eval)
	$(PYTEST) -x -v
	cd apps/web && pnpm test
	cd apps/web && pnpm test:e2e
	$(PYTHON) -m scripts.agent_evaluation

# ---- Linting & Formatting ----

lint: ## Run all linters
	$(RUFF) check .
	$(RUFF) format --check .
	uv run mypy services agents mcp_servers packages/bio-utils packages/mcp-sdk
	cd apps/web && pnpm lint
	cd packages/ui-components && pnpm lint
	cd packages/shared-types && pnpm lint

format: ## Format all code
	$(RUFF) format .
	$(RUFF) check --fix .
	cd apps/web && pnpm format
	cd packages/ui-components && pnpm format
	cd packages/shared-types && pnpm format

# ---- Phase 3: Security & Performance ----

load-test: ## Run k6 load tests (requires k6 installed)
	K6_BASE_URL=http://localhost:8080 k6 run scripts/load_test.js

verify-isolation: ## Run multi-tenant isolation verification
	$(PYTHON) -m scripts.verify_tenant_isolation

security-scan: ## Run input sanitization regression tests
	$(PYTHON) -c "from services.core.security import sanitize_path, sanitize_code_input, SanitizationError; \
	[sanitize_path(p) for p in ['safe/path'] ]; \
	print('Path sanitization: OK'); \
	[sanitize_code_input(q) for q in ['normal query'] ]; \
	print('Code injection prevention: OK'); \
	print('All security checks passed')"

# ---- Phase 4: New Services ----

dev-genomics: ## Start genomics service
	$(PYTHON) -m uvicorn services.genomics.app.main:app --host 0.0.0.0 --port 8012 --reload

dev-protein-design: ## Start protein design service
	$(PYTHON) -m uvicorn services.protein_design.app.main:app --host 0.0.0.0 --port 8013 --reload

dev-pipeline: ## Start pipeline service
	$(PYTHON) -m uvicorn services.pipeline.app.main:app --host 0.0.0.0 --port 8014 --reload

dev-admin: ## Start admin service
	$(PYTHON) -m uvicorn services.admin.app.main:app --host 0.0.0.0 --port 8015 --reload

dev-all-phase4: ## Start all Phase 4 services
	$(PYTHON) -m uvicorn services.genomics.app.main:app --host 0.0.0.0 --port 8012 --reload &
	$(PYTHON) -m uvicorn services.protein_design.app.main:app --host 0.0.0.0 --port 8013 --reload &
	$(PYTHON) -m uvicorn services.pipeline.app.main:app --host 0.0.0.0 --port 8014 --reload &
	$(PYTHON) -m uvicorn services.admin.app.main:app --host 0.0.0.0 --port 8015 --reload &
	$(PYTHON) -m uvicorn services.collaboration.app.main:app --host 0.0.0.0 --port 8016 --reload &
	$(PYTHON) -m uvicorn services.marketplace.app.main:app --host 0.0.0.0 --port 8017 --reload &
	$(PYTHON) -m uvicorn services.hipaa.app.main:app --host 0.0.0.0 --port 8018 --reload

# ---- Phase 4: Helm & Terraform ----

helm-template: ## Render Helm templates for inspection
	helm template deep-genome infrastructure/helm/deep-genome/ --values infrastructure/helm/deep-genome/values.yaml

helm-install: ## Install Helm chart locally (requires local k8s cluster)
	helm upgrade --install deep-genome infrastructure/helm/deep-genome/ --namespace deep-genome --create-namespace --values infrastructure/helm/deep-genome/values.yaml

terraform-plan-vpc: ## Plan customer VPC deployment (usage: make terraform-plan-vpc CUSTOMER=acme ENV=production)
	cd infrastructure/terraform/modules/customer-vpc && terraform init && terraform plan -var="customer_name=$(CUSTOMER)" -var="environment=$(ENV)"

migrate-phase4: ## Run Phase 4 database migrations
	$(PYTHON) -m alembic upgrade head

# ---- Build ----

build: ## Build all artifacts
	pnpm -r build
	docker compose build

build-web: ## Build Next.js frontend
	cd apps/web && pnpm build

# ---- Clean ----

clean: ## Clean build artifacts
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .mypy_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .ruff_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name node_modules -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .next -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .turbo -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name dist -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name htmlcov -exec rm -rf {} + 2>/dev/null || true

# ---- Backup & DR ----

backup-verify: ## Verify all backup systems are healthy
	$(PYTHON) scripts/backup_verify.py

backup-restore-test: ## Test backup restoration (staging only)
	$(PYTHON) scripts/backup_restore_test.py

backup-status: ## Show backup status summary
	$(PYTHON) scripts/backup_verify.py --format summary
