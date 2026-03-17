# Deep Genome Research

**AI-Native Bioinformatics SaaS Platform by AI.MeD Technologies**

Deep Genome Research modernizes the classic ExPASy portal architecture with agentic AI orchestration, Model Context Protocol (MCP) integration, and RAG-powered chatbots for proprietary genomic and proteomic datasets.

[![CI](https://github.com/AIMeD-ai/deep-genome-codex/actions/workflows/ci.yml/badge.svg)](https://github.com/AIMeD-ai/deep-genome-codex/actions/workflows/ci.yml)
[![Security Scan](https://github.com/AIMeD-ai/deep-genome-codex/actions/workflows/security-scan.yml/badge.svg)](https://github.com/AIMeD-ai/deep-genome-codex/actions/workflows/security-scan.yml)
[![License](https://img.shields.io/badge/license-Proprietary-blue.svg)]()

---

## Table of Contents

- [Overview](#overview)
- [Key Differentiators](#key-differentiators)
- [Architecture](#architecture)
- [Technology Stack](#technology-stack)
- [Repository Structure](#repository-structure)
- [Quick Start](#quick-start)
- [Development](#development)
- [Testing](#testing)
- [Deployment](#deployment)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [License](#license)

---

## Overview

Deep Genome Research is an enterprise-grade bioinformatics platform that combines:

- **11 Specialized AI Agents** orchestrated via LangGraph for autonomous research workflows
- **13 MCP Servers** wrapping bioinformatics tools (BLAST, UniProt, KEGG, ClinVar, and more)
- **Hybrid RAG Chatbot** with vector (Qdrant) + keyword (Elasticsearch) retrieval and hallucination guards
- **GPU-Accelerated Structure Prediction** via Chai-1, Boltz-2, and ESMFold on NVIDIA Triton
- **Multi-Tenant Isolation** with PostgreSQL Row-Level Security (RLS)
- **Enterprise Compliance** supporting SOC 2, HIPAA, and HITRUST CSF certifications

## Key Differentiators

| Feature | Deep Genome Research | Traditional Platforms |
|---------|---------------------|-----------------------|
| Tool Access | MCP servers (standardized, extensible) | Hard-coded API wrappers |
| Orchestration | LangGraph agents (stateful, resumable) | Manual pipelines |
| Data Privacy | Per-tenant RLS, MCP data vault | Shared databases |
| AI Transparency | Reasoning traces, confidence scores, citations | Black-box results |
| Structure Prediction | Chai-1, Boltz-2, ESMFold with quality assessment | Single model |
| User Experience | Progressive disclosure (AI summary + raw data) | Raw data only |

## Architecture

```
                        +------------------+
                        |   Next.js 15     |
                        |   App Router     |
                        |  (Mol*, Plotly,  |
                        |  AG Grid, Monaco)|
                        +--------+---------+
                                 |
                        +--------+---------+
                        |  Traefik Gateway |
                        |  (Rate Limiting, |
                        |   Auth Proxy)    |
                        +--------+---------+
                                 |
            +--------------------+--------------------+
            |                    |                    |
    +-------+-------+   +-------+-------+   +-------+-------+
    | FastAPI        |   | LangGraph     |   | MCP Gateway   |
    | Microservices  |   | Agent Runtime |   | (Tool Router) |
    | (26 services)  |   | (11 agents)   |   | (13 servers)  |
    +-------+-------+   +-------+-------+   +-------+-------+
            |                    |                    |
    +-------+--------------------+--------------------+-------+
    |            |            |            |            |
+---+---+  +---+---+  +---+---+  +---+---+  +---+---+
|Postgres|  |Qdrant |  |Elastic|  | Redis |  | MinIO |
|16 +RLS |  |Vector |  |Search |  |Cache  |  |  S3   |
+--------+  +-------+  +-------+  +-------+  +-------+
```

For detailed architecture documentation, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Technology Stack

### Frontend
| Component | Technology |
|-----------|-----------|
| Framework | Next.js 15 (App Router) |
| Language | TypeScript 5.7 |
| 3D Viewer | Mol* |
| Charts | Plotly.js |
| Tables | AG Grid |
| Editor | Monaco Editor |
| Graphs | Cytoscape.js |
| State | Zustand + React Query |
| Auth | Auth0 React SDK |
| CSS | Tailwind CSS v4 |

### Backend
| Component | Technology |
|-----------|-----------|
| Framework | FastAPI 0.115+ |
| Language | Python 3.12+ |
| ORM | SQLAlchemy 2.0 (async) |
| Migrations | Alembic |
| Agent Orchestration | LangGraph 0.2+ |
| LLM | Anthropic Claude (Sonnet/Opus) |
| Task Queue | Celery + Redis |
| Validation | Pydantic v2 |

### AI/ML Models
| Model | Purpose |
|-------|---------|
| Claude (Anthropic) | LLM reasoning and synthesis |
| ESM-2 650M | Protein sequence embeddings |
| DNABERT-2 | DNA sequence embeddings |
| Chai-1 | Protein structure prediction |
| Boltz-2 | Structure + affinity prediction |
| ESMFold | Fast structure prediction |
| AlphaMissense | Variant pathogenicity |
| EVE | Evolutionary variant effect |
| Evo 2 | Genomic sequence modeling |
| ESM-3 | Protein design |

### Infrastructure
| Component | Technology |
|-----------|-----------|
| Container Orchestration | Kubernetes (EKS) |
| IaC | Terraform |
| GitOps | ArgoCD |
| CI/CD | GitHub Actions |
| GPU Serving | NVIDIA Triton Inference Server |
| Monitoring | Prometheus + Grafana + Loki |
| Tracing | OpenTelemetry + Jaeger |

### Databases
| Database | Purpose |
|----------|---------|
| PostgreSQL 16 | Relational data, RLS multi-tenancy |
| Qdrant | Vector embeddings (protein, DNA, literature) |
| Elasticsearch 8 | BM25 keyword search, metadata filtering |
| Redis 7 | Caching, task queues, event bus |
| MinIO / S3 | Object storage (datasets, models, reports) |

## Repository Structure

```
deep-genome-codex/
├── apps/
│   ├── web/                    # Next.js 15 frontend (108 pages)
│   ├── api-gateway/            # Traefik routing configuration
│   └── docs/                   # Nextra documentation site
├── services/
│   ├── core/                   # Shared libraries (auth, db, logging, metrics)
│   ├── auth/                   # Authentication & SSO (port 8001)
│   ├── sequence/               # Sequence analysis (port 8002)
│   ├── structure/              # Structure prediction (port 8003)
│   ├── pathway/                # Pathway analysis (port 8004)
│   ├── rag/                    # RAG chatbot (port 8005)
│   ├── agent-orchestrator/     # LangGraph runtime (port 8006)
│   ├── mcp-gateway/            # MCP tool router (port 8007)
│   ├── dataset/                # Dataset management (port 8008)
│   ├── report/                 # Report generation (port 8009)
│   ├── notification/           # WebSocket & email (port 8010)
│   ├── embedding/              # ML embeddings (port 8011)
│   ├── admin/                  # Admin console (port 8015)
│   ├── billing/                # Stripe billing (port 8019)
│   └── [12 more services]     # genomics, protein_design, pipeline, etc.
├── agents/
│   ├── orchestrator/           # Central research coordinator
│   ├── sequence-analysis/      # BLAST, HMMER, Foldseek
│   ├── structure-prediction/   # Chai-1, Boltz-2, ESMFold
│   ├── pathway-analysis/       # KEGG, Reactome, STRING
│   ├── literature-mining/      # PubMed, bioRxiv RAG
│   ├── variant-effect/         # AlphaMissense, EVE, ClinVar
│   ├── report-generation/      # Publication-ready reports
│   └── [4 more agents]        # protein-design, scrna-seq, crispr, comparative
├── mcp-servers/
│   ├── sequence-search/        # BLAST, HMMER, Foldseek
│   ├── structure-prediction/   # Chai-1, Boltz-2, ESMFold
│   ├── pathway-lookup/         # KEGG, Reactome, STRING
│   ├── variant-annotation/     # ClinVar, gnomAD, AlphaMissense
│   ├── literature-mining/      # PubMed, bioRxiv extraction
│   ├── uniprot/                # UniProt lookup (26 tools)
│   ├── data-vault/             # Tenant-scoped data access
│   └── [5 more servers]       # genomics, protein-design, scrna-seq, etc.
├── packages/
│   ├── shared-types/           # TypeScript type definitions
│   ├── ui-components/          # React component library
│   ├── bio-utils/              # Python bioinformatics utilities
│   └── mcp-sdk/                # Internal MCP client SDK
├── pipelines/
│   └── nextflow/               # BLAST pipeline (DSL2)
├── infrastructure/
│   ├── terraform/              # AWS IaC (15 modules)
│   ├── k8s/                    # Kubernetes manifests + ArgoCD
│   ├── helm/                   # Helm chart (customer VPC)
│   └── docker/                 # Dockerfiles + monitoring configs
├── scripts/                    # Automation & evaluation scripts
├── tests/                      # Integration test suite
├── alembic/                    # Database migrations (6 versions)
├── .github/workflows/          # CI/CD pipelines (6 workflows)
├── docker-compose.yml          # Local development stack (21 services)
├── Makefile                    # Development commands
├── pyproject.toml              # Python workspace (UV)
├── package.json                # Node.js workspace (pnpm + Turbo)
└── IMPLEMENTATION_PLAN.md      # 6-phase, 24-month roadmap
```

## Quick Start

### Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| Python | 3.12+ | Backend services |
| Node.js | 20 LTS | Frontend application |
| Docker | 24+ | Local infrastructure |
| Docker Compose | 2.20+ | Service orchestration |
| UV | latest | Python package management |
| pnpm | 9.15+ | Node.js package management |
| Git | 2.40+ | Version control |

### 1. Clone and Install

```bash
git clone https://github.com/AIMeD-ai/deep-genome-codex.git
cd deep-genome-codex

# Install all dependencies
make install
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env with your API keys and configuration
```

Required environment variables:
- `ANTHROPIC_API_KEY` - Claude API access
- `AUTH0_DOMAIN`, `AUTH0_CLIENT_ID`, `AUTH0_CLIENT_SECRET` - Authentication
- All database credentials (defaults work for local Docker setup)

### 3. Start Development Stack

```bash
# Start all infrastructure services (PostgreSQL, Redis, Qdrant, Elasticsearch, etc.)
make dev

# In a separate terminal, run database migrations
make migrate

# Initialize vector and search indices
make init-db
```

### 4. Start Application Services

```bash
# Start all backend services
make dev-api

# Start the frontend
make dev-web
```

The application will be available at:
- **Frontend**: http://localhost:3000
- **API Gateway**: http://localhost:8080
- **Grafana Dashboard**: http://localhost:3001
- **Jaeger Tracing**: http://localhost:16686
- **MinIO Console**: http://localhost:9001

For the complete setup guide, see [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md).

## Development

### Common Commands

```bash
make install          # Install all dependencies
make dev              # Start local development stack
make dev-api          # Start backend services
make dev-web          # Start frontend
make dev-agents       # Start agent orchestrator
make lint             # Run all linters
make format           # Auto-format code
make migrate          # Apply database migrations
make migrate-create   # Create new migration
```

### Monorepo Tooling

- **Python**: UV workspace with 25+ members
- **Node.js**: pnpm workspaces with Turborepo orchestration
- **Pre-commit**: ruff, mypy, prettier, gitleaks hooks

## Testing

```bash
make test             # Run all test suites
make test-python      # Python unit tests (pytest)
make test-ts          # TypeScript unit tests (Vitest)
make test-integration # Integration tests (testcontainers)
make test-e2e         # End-to-end tests (Playwright)
make test-agents      # Agent evaluation (LangSmith)
make test-cov         # Coverage reports
```

### Test Infrastructure

- **Unit Tests**: pytest (Python), Vitest (TypeScript)
- **Integration Tests**: Testcontainers (PostgreSQL, Redis)
- **E2E Tests**: Playwright (Chromium, Firefox, Safari)
- **Agent Evaluation**: LangSmith traces for accuracy, latency, cost
- **Load Tests**: k6 for performance benchmarking
- **Security Tests**: Trivy, gitleaks, OWASP ZAP

## Deployment

### Environments

| Environment | Trigger | Strategy |
|-------------|---------|----------|
| Development | `make dev` | Docker Compose (local) |
| Staging | Push to `main` | Auto-deploy via ArgoCD |
| Production | Tag `v*` or manual | Canary (5% -> 25% -> 100%) |

### Infrastructure Provisioning

```bash
# Plan Terraform changes
cd infrastructure/terraform/environments/staging
terraform plan

# Deploy to Kubernetes via Helm
make helm-install

# Customer VPC deployment
make terraform-plan-vpc
```

For the complete deployment guide, see [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md).

## Documentation

| Document | Description |
|----------|-------------|
| [Setup Guide](docs/SETUP_GUIDE.md) | Detailed installation and configuration |
| [Architecture](docs/ARCHITECTURE.md) | System design and technical decisions |
| [User Manual](docs/USER_MANUAL.md) | Feature guide for end users |
| [API Reference](docs/API_REFERENCE.md) | REST API endpoint documentation |
| [Deployment Guide](docs/DEPLOYMENT_GUIDE.md) | Production deployment procedures |
| [Security](docs/SECURITY.md) | Security architecture and compliance |
| [Contributing](docs/CONTRIBUTING.md) | Development guidelines and workflow |
| [Implementation Plan](IMPLEMENTATION_PLAN.md) | 6-phase, 24-month product roadmap |
| [Disaster Recovery](infrastructure/dr-runbook.md) | DR procedures and runbook |

## Contributing

We welcome contributions. Please read [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) for guidelines on:

- Code standards and linting
- Branch naming and PR workflow
- Testing requirements
- Commit message conventions

## License

Proprietary - AI.MeD Technologies. All rights reserved.

---

Built with purpose by [AI.MeD Technologies](https://aimed.ai) | Modernizing bioinformatics for the AI era
