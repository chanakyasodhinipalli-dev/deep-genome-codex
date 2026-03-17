# Setup Guide

Complete installation and configuration guide for the Deep Genome Research platform.

---

## Table of Contents

- [Prerequisites](#prerequisites)
- [System Requirements](#system-requirements)
- [Installation](#installation)
- [Environment Configuration](#environment-configuration)
- [Database Setup](#database-setup)
- [Running the Platform](#running-the-platform)
- [GPU Setup (Optional)](#gpu-setup-optional)
- [IDE Configuration](#ide-configuration)
- [Troubleshooting](#troubleshooting)

---

## Prerequisites

### Required Software

| Tool | Minimum Version | Installation |
|------|----------------|-------------|
| **Python** | 3.12+ | [python.org](https://www.python.org/downloads/) |
| **Node.js** | 20 LTS | [nodejs.org](https://nodejs.org/) |
| **Docker** | 24+ | [docker.com](https://docs.docker.com/get-docker/) |
| **Docker Compose** | 2.20+ | Included with Docker Desktop |
| **UV** | latest | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| **pnpm** | 9.15+ | `npm install -g pnpm@latest` |
| **Git** | 2.40+ | [git-scm.com](https://git-scm.com/) |

### Optional Software

| Tool | Purpose | Installation |
|------|---------|-------------|
| **NVIDIA GPU Driver** | GPU-accelerated inference | [nvidia.com](https://www.nvidia.com/drivers) |
| **NVIDIA Container Toolkit** | Docker GPU support | [docs.nvidia.com](https://docs.nvidia.com/datacenter/cloud-native/) |
| **Terraform** | Infrastructure provisioning | `brew install terraform` |
| **kubectl** | Kubernetes management | `brew install kubectl` |
| **Helm** | Kubernetes package manager | `brew install helm` |
| **k6** | Load testing | `brew install k6` |
| **Nextflow** | Pipeline execution | `curl -s https://get.nextflow.io \| bash` |

## System Requirements

### Minimum (Development)

| Resource | Specification |
|----------|--------------|
| CPU | 4 cores |
| RAM | 16 GB |
| Disk | 50 GB SSD |
| OS | macOS 13+, Ubuntu 22.04+, Windows 11 (WSL2) |

### Recommended (Full Stack with GPU)

| Resource | Specification |
|----------|--------------|
| CPU | 8+ cores |
| RAM | 32 GB |
| Disk | 100 GB NVMe SSD |
| GPU | NVIDIA A100/H100 (40+ GB VRAM) |
| OS | Ubuntu 22.04 LTS |

---

## Installation

### Step 1: Clone the Repository

```bash
git clone https://github.com/AIMeD-ai/deep-genome-codex.git
cd deep-genome-codex
```

### Step 2: Install All Dependencies

```bash
make install
```

This command runs:
1. `uv sync --all-extras` - Installs all Python dependencies across the monorepo workspace (26 services, 11 agents, 13 MCP servers, 2 shared packages)
2. `pnpm install` - Installs all Node.js dependencies (frontend app, docs site, shared types, UI components)

### Step 3: Setup Pre-commit Hooks

```bash
uv run pre-commit install
```

This enables automatic linting and security scanning on every commit:
- **ruff** - Python linting and formatting
- **mypy** - Python type checking
- **prettier** - TypeScript/JSON formatting
- **gitleaks** - Secret detection

### Step 4: Verify Installation

```bash
# Verify Python
python --version  # Should be 3.12+

# Verify Node.js
node --version    # Should be 20+

# Verify Docker
docker --version  # Should be 24+

# Verify UV
uv --version

# Verify pnpm
pnpm --version    # Should be 9.15+
```

---

## Environment Configuration

### Step 1: Create Environment File

```bash
cp .env.example .env
```

### Step 2: Configure Required Variables

Edit `.env` and set the following required values:

#### General Settings

```env
ENVIRONMENT=development
LOG_LEVEL=DEBUG
SECRET_KEY=<generate-a-random-64-char-hex-string>
```

Generate a secret key:
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

#### Database Configuration (Docker defaults)

These defaults work with the included Docker Compose stack:

```env
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=deep_genome
POSTGRES_USER=dgr_admin
POSTGRES_PASSWORD=dgr_secure_password_2024

REDIS_URL=redis://localhost:6379/0

QDRANT_HOST=localhost
QDRANT_PORT=6333

ELASTICSEARCH_URL=http://localhost:9200
```

#### Authentication (Auth0)

Create a free Auth0 application at [auth0.com](https://auth0.com):

```env
AUTH0_DOMAIN=your-tenant.auth0.com
AUTH0_CLIENT_ID=your-client-id
AUTH0_CLIENT_SECRET=your-client-secret
AUTH0_AUDIENCE=https://api.deepgenome.aimed.ai

# Frontend Auth0
NEXT_PUBLIC_AUTH0_DOMAIN=your-tenant.auth0.com
NEXT_PUBLIC_AUTH0_CLIENT_ID=your-client-id
NEXT_PUBLIC_AUTH0_AUDIENCE=https://api.deepgenome.aimed.ai
```

#### AI/LLM Configuration

```env
ANTHROPIC_API_KEY=sk-ant-your-key-here
ANTHROPIC_MODEL=claude-sonnet-4-20250514
```

#### Object Storage (MinIO defaults for local dev)

```env
S3_ENDPOINT=http://localhost:9000
S3_ACCESS_KEY=minioadmin
S3_SECRET_KEY=minioadmin
S3_BUCKET_DATASETS=dgr-datasets
S3_BUCKET_REPORTS=dgr-reports
S3_BUCKET_MODELS=dgr-models
```

### Step 3: Configure Optional Variables

#### NVIDIA Triton (GPU inference)

```env
TRITON_HOST=localhost
TRITON_HTTP_PORT=8100
TRITON_GRPC_PORT=8101
```

#### Monitoring

```env
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317
GRAFANA_URL=http://localhost:3001
PROMETHEUS_URL=http://localhost:9090
JAEGER_ENDPOINT=http://localhost:14268/api/traces
```

#### LangSmith (Agent observability)

```env
LANGSMITH_API_KEY=ls-your-key-here
LANGSMITH_PROJECT=deep-genome-research
```

#### Stripe (Billing - Phase 5+)

```env
STRIPE_SECRET_KEY=sk_test_your-key
STRIPE_PUBLISHABLE_KEY=pk_test_your-key
STRIPE_WEBHOOK_SECRET=whsec_your-secret
```

---

## Database Setup

### Step 1: Start Infrastructure Services

```bash
make docker-up
```

This starts the complete local infrastructure stack:

| Service | Port | Purpose |
|---------|------|---------|
| PostgreSQL 16 | 5432 | Primary database |
| pgBouncer | 6432 | Connection pooling |
| Redis 7 | 6379 | Cache and task queue |
| Qdrant 1.12 | 6333 | Vector database |
| Elasticsearch 8.17 | 9200 | Full-text search |
| MinIO | 9000 / 9001 | Object storage |
| Jaeger | 16686 | Distributed tracing |
| Prometheus | 9090 | Metrics collection |
| Grafana | 3001 | Dashboards |
| Loki | 3100 | Log aggregation |

### Step 2: Verify Services Are Running

```bash
docker compose ps
```

All services should show `healthy` or `running` status. Wait 30-60 seconds for health checks to pass.

### Step 3: Run Database Migrations

```bash
make migrate
```

This applies all 6 Alembic migration versions:
1. `001_initial_schema` - Core tables (organizations, users, projects, datasets, conversations)
2. `002_phase2_schemas` - Workflow DAG, reasoning traces, structure predictions
3. `003_phase3_enterprise_hardening` - SSO, audit logging, security policies
4. `004_phase4_advanced_ai_enterprise` - Advanced AI features, admin console
5. `005_phase5_scale_gtm` - Billing, marketplace, partners
6. `006_phase6_enterprise_maturity` - HITRUST, federated learning, clinical trials

All tables are created with Row-Level Security (RLS) policies for multi-tenant data isolation.

### Step 4: Initialize Vector and Search Indices

```bash
make init-db
```

This runs two initialization scripts:

**Qdrant Collections:**
- `protein_embeddings` (1280 dimensions, cosine distance)
- `dna_embeddings` (768 dimensions, cosine distance)
- `literature_embeddings` (768 dimensions, cosine distance)

**Elasticsearch Indices:**
- `protein_metadata` - Protein accession, name, organism, gene names
- `variant_metadata` - Chromosome, position, ref/alt, gene, consequence
- `literature_metadata` - PMID, title, abstract, authors, journal, MeSH terms

---

## Running the Platform

### Option A: Full Stack (Recommended)

```bash
# Terminal 1: Infrastructure
make dev

# Terminal 2: Backend services (all 26 services)
make dev-api

# Terminal 3: Frontend
make dev-web
```

### Option B: Selective Services

```bash
# Start only core infrastructure
make docker-up

# Start individual backend services
cd services/auth && uv run uvicorn app.main:app --port 8001 --reload
cd services/sequence && uv run uvicorn app.main:app --port 8002 --reload
cd services/rag && uv run uvicorn app.main:app --port 8005 --reload

# Start the agent orchestrator
make dev-agents

# Start Phase 4 services
make dev-all-phase4
```

### Option C: Frontend Only (against remote API)

```bash
# Set the API URL to your staging/production environment
export NEXT_PUBLIC_API_URL=https://api.staging.deepgenome.aimed.ai

make dev-web
```

### Accessing the Platform

| Service | URL | Credentials |
|---------|-----|-------------|
| Web Application | http://localhost:3000 | Auth0 login |
| API Gateway | http://localhost:8080 | Bearer token |
| API Documentation | http://localhost:8001/docs | (Swagger UI) |
| Grafana | http://localhost:3001 | admin / admin |
| MinIO Console | http://localhost:9001 | minioadmin / minioadmin |
| Jaeger UI | http://localhost:16686 | (no auth) |
| Prometheus | http://localhost:9090 | (no auth) |

---

## GPU Setup (Optional)

GPU support is required for local inference with ESM-2, DNABERT-2, Chai-1, Boltz-2, and ESMFold.

### Step 1: Install NVIDIA Drivers

Ensure NVIDIA drivers are installed and `nvidia-smi` returns GPU information.

### Step 2: Install NVIDIA Container Toolkit

```bash
# Ubuntu/Debian
distribution=$(. /etc/os-release;echo $ID$VERSION_ID)
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/libnvidia-container.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt-get update && sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

### Step 3: Start GPU Services

```bash
make docker-gpu
```

This extends the standard Docker Compose stack with:
- **NVIDIA Triton Inference Server** (ports 8100-8102) - GPU model serving
- **ESM-2 Worker** - GPU-accelerated protein embedding generation

### Step 4: Verify GPU Access

```bash
docker exec -it dgr-triton nvidia-smi
```

---

## IDE Configuration

### VS Code (Recommended)

Install the following extensions:
- **Python** (ms-python.python)
- **Pylance** (ms-python.vscode-pylance)
- **Ruff** (charliermarsh.ruff)
- **ESLint** (dbaeumer.vscode-eslint)
- **Prettier** (esbenp.prettier-vscode)
- **Tailwind CSS IntelliSense** (bradlc.vscode-tailwindcss)
- **Docker** (ms-azuretools.vscode-docker)

Recommended workspace settings (`.vscode/settings.json`):

```json
{
  "python.defaultInterpreterPath": ".venv/bin/python",
  "python.analysis.typeCheckingMode": "basic",
  "[python]": {
    "editor.defaultFormatter": "charliermarsh.ruff",
    "editor.formatOnSave": true,
    "editor.codeActionsOnSave": {
      "source.fixAll.ruff": "explicit",
      "source.organizeImports.ruff": "explicit"
    }
  },
  "[typescript][typescriptreact]": {
    "editor.defaultFormatter": "esbenp.prettier-vscode",
    "editor.formatOnSave": true
  },
  "eslint.workingDirectories": ["apps/web", "packages/shared-types", "packages/ui-components"]
}
```

### PyCharm / IntelliJ

1. Open the project root directory
2. Configure Python interpreter: select `.venv/bin/python`
3. Enable ruff integration under Settings > Tools > Ruff
4. Mark `services/core` as a source root

---

## Troubleshooting

### Docker Compose Fails to Start

**Symptom**: Services fail health checks or crash on startup.

```bash
# Check service logs
docker compose logs postgres
docker compose logs elasticsearch

# Reset all volumes (destructive)
make docker-down
docker volume prune -f
make docker-up
```

**Common issues**:
- **Elasticsearch**: Requires `vm.max_map_count=262144`. Set with: `sudo sysctl -w vm.max_map_count=262144`
- **PostgreSQL**: Port 5432 may be in use by a local installation. Stop it or change `POSTGRES_PORT` in `.env`
- **Memory**: Docker Desktop needs at least 8 GB allocated (Settings > Resources)

### Python Dependency Conflicts

```bash
# Clean and reinstall
rm -rf .venv
uv sync --all-extras
```

### Node.js Dependency Issues

```bash
# Clean and reinstall
rm -rf node_modules apps/web/node_modules packages/*/node_modules
pnpm install
```

### Database Migration Errors

```bash
# Check current migration state
uv run alembic current

# Downgrade and re-apply
uv run alembic downgrade -1
uv run alembic upgrade head
```

### Auth0 Configuration

Ensure your Auth0 application is configured with:
- **Application Type**: Single Page Application
- **Allowed Callback URLs**: `http://localhost:3000/api/auth/callback`
- **Allowed Logout URLs**: `http://localhost:3000`
- **Allowed Web Origins**: `http://localhost:3000`
- **API Audience**: Must match `AUTH0_AUDIENCE` in `.env`

### Port Conflicts

Default ports used by the platform:

| Port | Service |
|------|---------|
| 3000 | Next.js frontend |
| 3001 | Grafana |
| 5432 | PostgreSQL |
| 6333 | Qdrant |
| 6379 | Redis |
| 6432 | pgBouncer |
| 8001-8019 | Backend microservices |
| 8080 | Traefik API Gateway |
| 9000/9001 | MinIO |
| 9090 | Prometheus |
| 9200 | Elasticsearch |
| 14268/16686 | Jaeger |

To find and kill processes using a port:

```bash
lsof -i :3000
kill -9 <PID>
```

---

## Next Steps

- Read the [Architecture Guide](ARCHITECTURE.md) to understand system design
- Follow the [User Manual](USER_MANUAL.md) to explore platform features
- Review the [API Reference](API_REFERENCE.md) for integration details
- See the [Contributing Guide](CONTRIBUTING.md) for development workflow
