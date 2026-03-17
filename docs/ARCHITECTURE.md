# Architecture Guide

Technical architecture documentation for the Deep Genome Research platform.

---

## Table of Contents

- [System Overview](#system-overview)
- [Design Principles](#design-principles)
- [Component Architecture](#component-architecture)
- [Data Architecture](#data-architecture)
- [AI Agent Architecture](#ai-agent-architecture)
- [MCP Server Architecture](#mcp-server-architecture)
- [Security Architecture](#security-architecture)
- [Infrastructure Architecture](#infrastructure-architecture)
- [Observability Architecture](#observability-architecture)
- [Key Technical Decisions](#key-technical-decisions)

---

## System Overview

Deep Genome Research is a multi-tier, microservices-based platform built on four primary layers:

```
┌─────────────────────────────────────────────────────────────────┐
│                     PRESENTATION LAYER                          │
│  Next.js 15 App Router  |  Mol*  |  Plotly  |  Monaco  |  AG   │
│  Zustand + React Query  |  Auth0 SDK  |  WebSocket Client      │
├─────────────────────────────────────────────────────────────────┤
│                     API GATEWAY LAYER                           │
│  Traefik v3  |  Rate Limiting  |  TLS  |  Auth Proxy  |  CORS  │
├─────────────────────────────────────────────────────────────────┤
│                     APPLICATION LAYER                           │
│  ┌──────────┐  ┌───────────┐  ┌───────────┐  ┌──────────────┐ │
│  │ FastAPI   │  │ LangGraph │  │    MCP    │  │   Celery     │ │
│  │ Services  │  │  Agents   │  │  Servers  │  │   Workers    │ │
│  │ (26 svcs) │  │(11 agents)│  │(13 srvrs) │  │  (queues)    │ │
│  └──────────┘  └───────────┘  └───────────┘  └──────────────┘ │
├─────────────────────────────────────────────────────────────────┤
│                     DATA LAYER                                  │
│  PostgreSQL 16  |  Qdrant  |  Elasticsearch  |  Redis  |  S3   │
│  (RLS tenancy)  | (vectors)| (BM25 search)   | (cache) |(blobs)│
└─────────────────────────────────────────────────────────────────┘
```

## Design Principles

### 1. MCP as Connective Tissue

Every bioinformatics tool is accessed exclusively through MCP (Model Context Protocol) servers. This provides:

- **Standardized interface** - All tools expose the same JSON-RPC schema
- **Independent scaling** - Each MCP server scales based on its own demand
- **Security boundary** - Input sanitization, sandboxing, and kill switches per tool
- **Composability** - Agents discover and combine tools at runtime via the MCP registry

### 2. Agentic Orchestration as Moat

LangGraph agents autonomously plan, execute, and iterate on research workflows:

- **Stateful execution** - PostgreSQL checkpointing allows resume-on-failure
- **Human-in-the-loop** - Interrupt mechanism for high-risk operations (variant effect, clinical)
- **Parallel dispatch** - LangGraph `Send` API enables concurrent agent execution
- **Reasoning transparency** - Every step produces a typed reasoning trace

### 3. Proprietary Data Never Leaves Tenant Boundary

- PostgreSQL Row-Level Security (RLS) enforces org-level isolation at the database layer
- MCP Data Vault server provides tenant-scoped access to proprietary datasets
- All vector and search indices include `org_id` for tenant filtering
- Audit logging tracks every data access operation

### 4. Transparent AI Reasoning

- Every AI-generated result includes confidence scores, citations, and reasoning traces
- Hallucination guard verifies citations (PMID, DOI, UniProt, ClinVar) against known databases
- Report generation tracks provenance for every factual claim
- Progressive disclosure: AI summaries first, raw data on expand

---

## Component Architecture

### Frontend (apps/web)

```
apps/web/src/
├── app/                        # Next.js App Router pages
│   ├── (auth)/                 # Login flow (Auth0 redirect)
│   └── (dashboard)/            # Authenticated pages
│       ├── analyses/           # Active research workflows
│       ├── sequence/           # Sequence analysis workbench
│       ├── structure/          # 3D structure viewer (Mol*)
│       ├── pathways/           # Pathway explorer (Cytoscape)
│       ├── datasets/           # Upload & manage datasets
│       ├── reports/            # Report builder
│       ├── admin/              # Admin console (billing, users, compliance)
│       └── [10+ more pages]    # Genomics, protein design, CRISPR, etc.
├── components/                 # React components
│   ├── chat/                   # RAG chatbot panel (SSE streaming)
│   ├── structure/              # Mol* 3D viewer wrapper
│   ├── sequence/               # Monaco editor with FASTA highlighting
│   ├── pathway/                # Cytoscape network visualization
│   ├── workflow/               # Agent DAG visualization
│   └── shared/                 # Design system components
├── lib/
│   ├── api/                    # HTTP client with retry + SSE support
│   ├── stores/                 # Zustand state management
│   └── hooks/                  # Custom React hooks (useChat, useUser)
└── middleware.ts               # CSP nonce, security headers
```

**Key patterns:**
- **Server Components** by default; Client Components only where interactivity is needed
- **React Query** for all server state (caching, refetching, optimistic updates)
- **Zustand** for client-side UI state (sidebar, command palette, selections)
- **SSE streaming** for real-time chat responses and workflow progress

### Backend Services (services/)

Each service follows a consistent structure:

```
services/<service>/
├── app/
│   ├── main.py                 # FastAPI app factory
│   ├── config.py               # Pydantic settings
│   ├── routes.py               # API endpoints
│   ├── service.py              # Business logic
│   ├── schemas.py              # Request/response models
│   └── models.py               # SQLAlchemy models (optional)
├── tests/
│   ├── test_routes.py          # API tests
│   └── test_service.py         # Unit tests
└── pyproject.toml              # Package dependencies
```

**Shared core library (services/core/):**

| Module | Purpose |
|--------|---------|
| `auth.py` | JWT validation, JWKS caching, RBAC, tenant context |
| `database.py` | Async SQLAlchemy, RLS policies, TenantMixin |
| `config.py` | Pydantic BaseSettings, env loading |
| `logging.py` | Structured logging (structlog), request middleware |
| `metrics.py` | Prometheus counters, histograms, gauges |
| `middleware.py` | Request ID, auth, CORS, rate limiting |
| `redis.py` | Async Redis client, cache wrapper |
| `s3.py` | Async S3/MinIO operations, presigned URLs |
| `events.py` | Redis Pub/Sub event bus |
| `rate_limiter.py` | Token bucket rate limiting |
| `mcp_sandbox.py` | Circuit breaker, kill switch, execution sandbox |
| `hallucination_guard.py` | Citation extraction, verification, confidence scoring |
| `gpu_cost_controller.py` | GPU budget tracking, provider selection, spot handling |
| `model_registry.py` | Model lookup, fallback chains, license auditing |
| `agent_metrics.py` | Agent-level latency, cost, accuracy tracking |
| `audit.py` | Immutable audit log for all data access |

### Service Catalog

| Service | Port | Responsibilities |
|---------|------|-----------------|
| **auth** | 8001 | Login, signup, OAuth2.1, SAML/OIDC SSO, RBAC, onboarding |
| **sequence** | 8002 | Sequence search (ESM-2/DNABERT-2 via Triton), BLAST jobs, validation, annotation |
| **structure** | 8003 | Structure prediction (Chai-1, Boltz-2, ESMFold), GPU job queue |
| **pathway** | 8004 | Pathway enrichment, network graphs, drug targets |
| **rag** | 8005 | Hybrid RAG chatbot (vector + BM25), multi-turn conversations, citations |
| **agent-orchestrator** | 8006 | LangGraph workflow execution, state checkpointing |
| **mcp-gateway** | 8007 | MCP server routing, lifecycle management, authentication |
| **dataset** | 8008 | Upload (S3 presigned URLs), processing pipeline, format validation |
| **report** | 8009 | PDF/DOCX/Markdown generation, template rendering, figure embedding |
| **notification** | 8010 | WebSocket real-time updates, email notifications |
| **embedding** | 8011 | ESM-2, DNABERT-2, PubMedBERT embedding generation |
| **admin** | 8015 | User management, usage analytics, compliance dashboards |
| **billing** | 8019 | Stripe subscriptions, usage metering, credit system |
| **genomics** | - | Evo 2 genomic analysis, variant calling |
| **protein_design** | - | ESM-3 protein design workflows |
| **pipeline** | - | Nextflow pipeline orchestration |
| **collaboration** | - | Team workspaces, project RBAC |
| **marketplace** | - | Third-party API integrations |
| **hipaa** | - | PHI handling, encryption, BAA management |
| **hitrust** | - | HITRUST CSF compliance (72 controls) |
| **clinical_trials** | - | FHIR, REDCap, CDISC integration |
| **model_finetuning** | - | LoRA and full fine-tuning service |
| **federated_learning** | - | FedAvg, FedProx, differential privacy |
| **wetlab** | - | Opentrons, Hamilton, Benchling LIMS integration |

---

## Data Architecture

### PostgreSQL 16 (Primary Relational Store)

```
organizations (tenant root)
├── users                       # Members with roles
├── projects                    # Research projects
├── datasets                    # Uploaded files
├── conversations               # Chat sessions
│   └── chat_messages           # Individual messages with citations
├── research_workflows          # Agent workflow instances
│   ├── agent_tasks             # Per-agent task execution
│   ├── workflow_nodes          # DAG visualization state
│   └── reasoning_traces        # Step-by-step reasoning
├── structure_predictions       # 3D structure results
├── pathway_analyses            # Pathway enrichment results
├── reports                     # Generated reports
│   └── report_sections         # Per-section content
├── notifications               # User notifications
├── audit_logs                  # Immutable access log
├── sso_connections             # SAML/OIDC configurations
├── security_policies           # Per-org security settings
├── api_keys                    # Service API keys
├── subscriptions               # Billing subscriptions
└── credit_balances             # Usage credit tracking
```

**Multi-tenancy**: Every tenant-scoped table includes an `org_id` column with RLS policies:
```sql
CREATE POLICY tenant_isolation ON datasets
  USING (org_id = current_setting('app.current_org_id')::uuid);
```

**Connection pooling**: pgBouncer in transaction mode (port 6432) sits in front of PostgreSQL.

### Qdrant (Vector Database)

| Collection | Dimensions | Distance | Use Case |
|------------|-----------|----------|----------|
| `protein_embeddings` | 1280 | Cosine | ESM-2 protein sequence similarity |
| `dna_embeddings` | 768 | Cosine | DNABERT-2 DNA sequence similarity |
| `literature_embeddings` | 768 | Cosine | PubMedBERT literature retrieval |

Each collection is indexed by `org_id`, `dataset_id`, and entity-specific fields for filtered search.

### Elasticsearch 8 (Full-Text Search)

| Index | Purpose |
|-------|---------|
| `protein_metadata` | Protein accession, name, organism, gene names |
| `variant_metadata` | Chromosome, position, gene, consequence |
| `literature_metadata` | PMID, title, abstract, authors, MeSH terms |

### Hybrid Retrieval

The RAG service combines vector and keyword search using Reciprocal Rank Fusion (RRF):

```
Query → ┬─ Qdrant (semantic, top-k) ──┬─ RRF Fusion → Re-ranked results
        └─ Elasticsearch (BM25, top-k)─┘
```

### Redis 7

| Database | Purpose |
|----------|---------|
| db0 | General caching (API responses, user sessions) |
| db1 | Celery task broker (BLAST jobs, dataset processing) |
| db2 | Event bus (Redis Pub/Sub for inter-service events) |
| db3 | Agent checkpoints (LangGraph state persistence) |

### S3 / MinIO (Object Storage)

| Bucket | Contents |
|--------|----------|
| `dgr-datasets` | Uploaded FASTA, VCF, BAM, CSV, PDF files |
| `dgr-reports` | Generated PDF/DOCX reports |
| `dgr-models` | ML model weights and checkpoints |
| `dgr-backups` | Database backup snapshots |
| `dgr-audit` | Audit log archives |

---

## AI Agent Architecture

### LangGraph Orchestration

The Research Orchestrator agent coordinates all specialized agents using a stateful DAG:

```
                    ┌─────────┐
                    │ Planner │  ← Analyzes user question, creates research plan
                    └────┬────┘
                         │
                    ┌────┴────┐
                    │ Router  │  ← Selects next agent(s) based on plan
                    └────┬────┘
                         │
               ┌─────────┼─────────┐
               │         │         │         (parallel dispatch via Send API)
        ┌──────┴───┐ ┌───┴────┐ ┌─┴────────┐
        │ Sequence │ │Pathway │ │Literature │
        │ Analysis │ │Analysis│ │  Mining   │
        └──────┬───┘ └───┬────┘ └─┬────────┘
               │         │        │
               └─────────┼────────┘
                         │
                   ┌─────┴─────┐
                   │ Collector │  ← Aggregates results from all agents
                   └─────┬─────┘
                         │
                   ┌─────┴──────┐
                   │Synthesizer │  ← Claude generates unified analysis
                   └─────┬──────┘       with hallucination checking
                         │
                      ┌──┴──┐
                      │ END │
                      └─────┘
```

### Agent State (TypedDict)

```python
class ResearchState(TypedDict):
    question: str                    # User's research question
    project_id: str                  # Scoping
    org_id: str                      # Tenant isolation
    plan: list[dict]                 # Research plan steps
    current_step: int                # Execution progress
    agent_results: dict[str, Any]    # Results from each agent
    synthesis: str                   # Final synthesized answer
    citations: list[dict]            # Verified citations
    status: str                      # running/completed/failed
    reasoning_traces: list[dict]     # Step-by-step provenance
    node_statuses: dict[str, str]    # DAG visualization state
    human_input: Optional[str]       # Human-in-the-loop response
    pending_approval: bool           # Awaiting human review
```

### Human-in-the-Loop

The orchestrator interrupts execution for:
- **Destructive agents**: variant-effect (pathogenicity scoring)
- **High-risk keywords**: clinical, patient, diagnostic, treatment, drug
- **Confidence threshold**: Results below configurable threshold

LangGraph's `interrupt()` mechanism pauses the graph and resumes when the user provides input via the frontend.

### Agent Catalog

| Agent | Key Tools | Special Features |
|-------|-----------|-----------------|
| **Orchestrator** | Agent dispatch, progress notification | Parallel dispatch, human review |
| **Sequence Analysis** | BLAST, HMMER, Foldseek, InterPro | Auto-detect sequence type, checkpointing |
| **Structure Prediction** | Chai-1, Boltz-2, ESMFold | Model fallback chain, pLDDT quality gates |
| **Pathway Analysis** | KEGG, Reactome, STRING, Open Targets | Enrichment statistics, drug target identification |
| **Literature Mining** | PubMed, bioRxiv | Hybrid retrieval (RRF), citation extraction |
| **Variant Effect** | AlphaMissense, EVE, ClinVar, gnomAD | Pathogenicity scoring, population frequency |
| **Report Generation** | Template rendering, PDF export | Provenance tracking, quality scoring |
| **Protein Design** | ESM-3 via EvolutionaryScale Forge | Novel sequence generation |
| **scRNA-seq** | Scanpy, UMAP, clustering | Single-cell analysis workflows |
| **CRISPR Design** | Guide selection, off-target scoring | Specificity and efficiency optimization |
| **Comparative Genomics** | Multi-species alignment, synteny | Cross-species analysis |

---

## MCP Server Architecture

### Three-Tier MCP Hierarchy

```
Tier 1: Bioinformatics Tool Servers
├── sequence-search     (BLAST, HMMER, Foldseek)
├── structure-prediction (Chai-1, Boltz-2, ESMFold)
├── pathway-lookup      (KEGG, Reactome, STRING, 22 tools)
├── variant-annotation  (ClinVar, gnomAD, AlphaMissense)
├── literature-mining   (PubMed, bioRxiv, 11 tools)
├── uniprot             (UniProt lookup, 26 tools)
├── genomics            (Evo 2, variant calling)
├── protein-design      (ESM-3 design)
├── scrna-seq           (Single-cell tools, 11 tools)
├── crispr-design       (Guide selection, 10 tools)
└── clinical-data       (FHIR, REDCap, CDISC)

Tier 2: Database Access Servers
└── (Accessed via services, not direct MCP)

Tier 3: Proprietary Data Vault
└── data-vault          (Tenant-scoped data access)
```

### MCP Server Structure

Each MCP server implements the same pattern:

```python
# server.py - FastAPI MCP endpoint
@app.post("/tools/{tool_name}")
async def invoke_tool(tool_name: str, request: MCPToolCall):
    tool = registry.get(tool_name)
    result = await tool.execute(request.arguments)
    return MCPToolResult(content=result)

@app.get("/tools")
async def list_tools():
    return [tool.schema() for tool in registry.all()]
```

### MCP Security (services/core/mcp_sandbox.py)

- **Circuit Breaker**: Tracks failure rates per tool; opens circuit after threshold
- **Kill Switch**: Instantly disable any tool without redeployment
- **Execution Sandbox**: Timeout enforcement, concurrency limits
- **Input Sanitization**: Validates all tool inputs against Pydantic schemas
- **Error Recording**: All failures logged for observability

### MCP Client SDK (packages/mcp-sdk)

```python
from mcp_sdk import MCPRegistry

registry = MCPRegistry()
registry.register("sequence-search", url="http://mcp-sequence:8000")
registry.register("pathway-lookup", url="http://mcp-pathway:8000")

# Discover all available tools
tools = await registry.discover_tools()

# Call a specific tool
result = await registry.call_tool(
    server="sequence-search",
    tool="blast_search",
    arguments={"sequence": "MVLSPADKTNV...", "database": "swissprot"}
)
```

---

## Security Architecture

### Authentication Flow

```
Browser → Auth0 → JWT Token → Traefik Gateway → FastAPI Middleware
                                                       │
                                          ┌────────────┴────────────┐
                                          │ JWT Validation          │
                                          │ JWKS Caching (1h TTL)   │
                                          │ Role Extraction          │
                                          │ Tenant Context Setting   │
                                          │ RLS Policy Activation    │
                                          └─────────────────────────┘
```

### Authorization Model

| Role | Permissions |
|------|------------|
| **owner** | Full organization control, billing, member management |
| **admin** | User management, project creation, SSO configuration |
| **member** | Run analyses, upload datasets, view reports |
| **viewer** | Read-only access to shared projects and reports |

### Data Isolation Layers

1. **Network**: Kubernetes NetworkPolicies restrict pod-to-pod communication
2. **Gateway**: Traefik enforces rate limiting and authentication
3. **Application**: FastAPI middleware injects tenant context into every request
4. **Database**: PostgreSQL RLS policies enforce org-level isolation
5. **Search**: Qdrant and Elasticsearch queries always include `org_id` filter
6. **Storage**: S3 paths are prefixed with `org_id/`
7. **Audit**: Every data access is logged to immutable audit table

For detailed security documentation, see [SECURITY.md](SECURITY.md).

---

## Infrastructure Architecture

### Kubernetes Topology (EKS)

```
EKS Cluster
├── Namespace: deep-genome
│   ├── Deployments (26 services + workers)
│   ├── Services (ClusterIP)
│   ├── Ingress (Traefik)
│   ├── HPA (autoscaling)
│   ├── NetworkPolicies
│   └── ConfigMaps / Secrets
├── Node Groups
│   ├── general (m6i.xlarge) - API services
│   ├── compute (c6i.2xlarge) - CPU-intensive tasks
│   └── gpu (p4d.24xlarge / p5.48xlarge) - A100/H100 inference
└── ArgoCD (GitOps controller)
```

### Deployment Strategy

| Environment | Strategy | Rollback |
|-------------|----------|----------|
| Development | Docker Compose (local) | N/A |
| Staging | ArgoCD auto-sync, prune, self-heal | Automatic |
| Production | Canary: 5% → 25% → 100% | Automated on failure |

### Terraform Modules

| Module | Resources |
|--------|-----------|
| `eks` | EKS cluster, node groups, IRSA, autoscaling |
| `rds` | Aurora PostgreSQL (Multi-AZ, Global DB option) |
| `qdrant` | Qdrant on Kubernetes |
| `redis` | ElastiCache (cluster mode) |
| `elasticsearch` | Elasticsearch multi-node cluster |
| `s3` | Buckets with versioning, lifecycle policies |
| `gpu` | GPU node pools (A100/H100 instance families) |
| `gpu-enterprise` | Enterprise GPU infrastructure (16-32 H100s) |
| `enterprise-storage` | FSx Lustre, EFS for high-throughput |
| `backup` | RDS snapshots, cross-region replication |
| `multi-region` | Aurora Global DB, CloudFront failover |
| `cloudfront` | CDN for static assets |
| `marketplace` | AWS/GCP Marketplace entitlement processing |
| `customer-vpc` | Customer self-hosted deployment templates |

---

## Observability Architecture

```
Services → OpenTelemetry SDK
              │
    ┌─────────┼────────────┐
    │         │            │
┌───┴───┐ ┌──┴───┐  ┌─────┴─────┐
│Jaeger │ │Prom  │  │   Loki    │
│Traces │ │Metrics│  │   Logs    │
└───┬───┘ └──┬───┘  └─────┬─────┘
    │        │             │
    └────────┴──────┬──────┘
                    │
              ┌─────┴─────┐
              │  Grafana   │  ← Unified dashboards
              └─────┬─────┘
                    │
              ┌─────┴──────┐
              │AlertManager │  → Slack / PagerDuty
              └────────────┘
```

### Dashboards

Pre-built Grafana dashboards cover:
- API latency (p50, p95, p99) per service
- GPU utilization and cost tracking
- Agent execution time and success rates
- MCP tool invocation counts and error rates
- Database connection pool utilization
- Cache hit rates

### Agent Observability (LangSmith)

- Every agent execution is traced with LangSmith
- Evaluation datasets measure accuracy, latency, and cost
- `scripts/agent_evaluation.py` runs automated evaluation suites

---

## Key Technical Decisions

| Decision | Rationale |
|----------|-----------|
| **MCP for all tool access** | Standardized interface, independent scaling, security boundaries, composability |
| **LangGraph over CrewAI** | Stateful graphs with checkpointing, native parallel dispatch, interrupt support |
| **PostgreSQL RLS for multi-tenancy** | Database-level enforcement, no application bugs can leak data |
| **Hybrid RAG (vector + BM25)** | Better recall than either alone; RRF fusion balances precision and recall |
| **UV + pnpm monorepo** | UV is 10-100x faster than pip; pnpm is strict and efficient; Turbo handles orchestration |
| **Async everywhere** | FastAPI + SQLAlchemy async + asyncpg maximizes throughput under I/O-bound workloads |
| **ArgoCD GitOps** | Declarative deployments, audit trail, automatic drift detection |
| **Helm for customer VPC** | Self-hosted deployments need a single configurable chart |
| **Traefik over Kong** | Lighter weight, native Kubernetes support, simpler configuration |
| **Testcontainers** | Integration tests with real PostgreSQL and Redis, not mocks |
