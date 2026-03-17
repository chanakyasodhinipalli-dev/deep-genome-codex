# Contributing Guide

Development guidelines, workflow, and standards for the Deep Genome Research platform.

---

## Table of Contents

- [Development Workflow](#development-workflow)
- [Branch Strategy](#branch-strategy)
- [Commit Conventions](#commit-conventions)
- [Code Standards](#code-standards)
- [Testing Requirements](#testing-requirements)
- [Pull Request Process](#pull-request-process)
- [Architecture Guidelines](#architecture-guidelines)
- [Adding a New Service](#adding-a-new-service)
- [Adding a New Agent](#adding-a-new-agent)
- [Adding a New MCP Server](#adding-a-new-mcp-server)

---

## Development Workflow

### Initial Setup

```bash
git clone https://github.com/AIMeD-ai/deep-genome-codex.git
cd deep-genome-codex
make install
uv run pre-commit install
cp .env.example .env
# Edit .env with your configuration
make dev
```

See [SETUP_GUIDE.md](SETUP_GUIDE.md) for detailed setup instructions.

### Daily Workflow

```bash
# Pull latest changes
git pull origin main

# Create a feature branch
git checkout -b feat/your-feature-name

# Start the development stack
make dev

# Make changes, run tests
make test
make lint

# Commit and push
git add <files>
git commit -m "feat(service): description of change"
git push origin feat/your-feature-name

# Create a pull request on GitHub
```

---

## Branch Strategy

### Branch Naming

| Prefix | Purpose | Example |
|--------|---------|---------|
| `feat/` | New feature | `feat/scrna-seq-agent` |
| `fix/` | Bug fix | `fix/blast-timeout-handling` |
| `refactor/` | Code improvement (no behavior change) | `refactor/sequence-service-async` |
| `docs/` | Documentation only | `docs/api-reference-update` |
| `test/` | Test additions or fixes | `test/pathway-integration-tests` |
| `infra/` | Infrastructure changes | `infra/gpu-autoscaling-keda` |
| `chore/` | Maintenance tasks | `chore/dependency-updates` |

### Branch Lifecycle

```
main ──────────────────────────────────────────────────►
  │                                          │
  └── feat/my-feature ──── PR ──── merge ────┘
```

- `main` is the primary branch; all PRs merge into `main`
- Staging deploys automatically from `main`
- Production deploys from version tags (`v*`)
- Delete branches after merge

---

## Commit Conventions

Follow [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <description>

[optional body]

[optional footer(s)]
```

### Types

| Type | Description |
|------|-------------|
| `feat` | New feature |
| `fix` | Bug fix |
| `docs` | Documentation changes |
| `test` | Adding or fixing tests |
| `refactor` | Code change that neither fixes a bug nor adds a feature |
| `perf` | Performance improvement |
| `ci` | CI/CD changes |
| `chore` | Maintenance (dependency updates, configs) |
| `infra` | Infrastructure changes |

### Scopes

| Scope | Area |
|-------|------|
| `auth` | Authentication service |
| `sequence` | Sequence service |
| `structure` | Structure service |
| `pathway` | Pathway service |
| `rag` | RAG chatbot service |
| `agents` | Agent orchestration |
| `mcp` | MCP servers or gateway |
| `web` | Frontend application |
| `infra` | Infrastructure (Terraform, K8s, Docker) |
| `core` | Shared core library |
| `billing` | Billing service |

### Examples

```
feat(agents): add parallel dispatch for multi-agent workflows
fix(sequence): handle timeout in ESM-2 embedding generation
docs(api): update sequence service OpenAPI descriptions
test(mcp): add circuit breaker integration tests
refactor(core): extract tenant context into middleware
perf(rag): implement caching for frequent embedding lookups
ci: add Trivy container scanning to CI pipeline
infra(gpu): configure KEDA autoscaling for structure prediction
```

---

## Code Standards

### Python (Backend)

**Formatter**: ruff format
**Linter**: ruff check
**Type checker**: mypy (with pydantic plugin)

```bash
# Run all Python checks
make lint
```

Key rules:
- Python 3.12+ syntax (use `type X = ...` union types, `match/case`)
- Async/await for all I/O operations
- Pydantic v2 for all data validation
- Type hints on all function signatures
- No `# type: ignore` without justification
- Maximum line length: 120 characters

**Project structure per service:**

```python
# routes.py - API endpoints
@router.post("/search", response_model=SearchResponse)
async def search(
    request: SearchRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> SearchResponse:
    service = SequenceService(db)
    return await service.search(request, user.org_id)

# service.py - Business logic (no HTTP concerns)
class SequenceService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def search(self, request: SearchRequest, org_id: UUID) -> SearchResponse:
        ...

# schemas.py - Pydantic models
class SearchRequest(BaseModel):
    sequence: str = Field(..., min_length=1, max_length=50000)
    sequence_type: SequenceType
    top_k: int = Field(default=10, ge=1, le=100)
```

### TypeScript (Frontend)

**Formatter**: prettier
**Linter**: eslint (Next.js core-web-vitals)
**Type checker**: tsc --noEmit

```bash
# Run all TypeScript checks
pnpm turbo lint type-check
```

Key rules:
- Strict TypeScript (no `any` without justification)
- React Server Components by default; `'use client'` only where needed
- Import types from `@deep-genome/shared-types`
- Use React Query for all server state
- Use Zustand for client-side UI state
- Tailwind CSS for styling (no inline styles or CSS modules)

### Database

- All tenant-scoped tables must have `org_id` column with RLS policy
- Use `TenantMixin` from `services/core/database.py`
- UUID primary keys (use `uuid7` for time-ordered IDs)
- Always create Alembic migrations (never modify database manually)
- Use `JSONB` for semi-structured data

---

## Testing Requirements

### Coverage Targets

| Area | Minimum Coverage |
|------|-----------------|
| Core library | 90% |
| Service logic | 80% |
| API routes | 80% |
| Agent logic | 70% |
| MCP tools | 80% |
| Frontend components | 70% |

### Test Types

**Unit Tests (required for all PRs):**
```bash
make test-python    # pytest for Python
make test-ts        # Vitest for TypeScript
```

**Integration Tests (required for service changes):**
```bash
make test-integration  # Testcontainers (real PostgreSQL + Redis)
```

**E2E Tests (required for frontend changes):**
```bash
make test-e2e  # Playwright
```

**Agent Evaluation (required for agent changes):**
```bash
make test-agents  # LangSmith evaluation
```

### Writing Tests

**Python test example:**
```python
import pytest
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_sequence_search(async_client: AsyncClient, auth_headers: dict):
    response = await async_client.post(
        "/api/v1/sequence/search",
        json={"sequence": "MVLSPADKTNV", "sequence_type": "protein", "top_k": 5},
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert "results" in data
    assert len(data["results"]) <= 5
```

**Use test factories:**
```python
from tests.factories import DatasetFactory, UserFactory

def test_dataset_creation():
    user = UserFactory()
    dataset = DatasetFactory(org_id=user.org_id)
    assert dataset.org_id == user.org_id
```

### Test Fixtures

The root `conftest.py` provides:
- `postgres_container` - Real PostgreSQL via testcontainers
- `redis_container` - Real Redis via testcontainers
- `async_session` - Per-test database session with automatic rollback
- `mock_settings` - Configuration overrides for testing
- `auth_headers` - Pre-configured JWT headers

---

## Pull Request Process

### PR Requirements

- [ ] Branch is up to date with `main`
- [ ] All CI checks pass (lint, type-check, test, security scan)
- [ ] Code follows project conventions
- [ ] Tests added or updated for changes
- [ ] No secrets or credentials in code
- [ ] Documentation updated if API changes

### PR Template

```markdown
## Summary
Brief description of what this PR does.

## Changes
- List of specific changes

## Test Plan
- [ ] Unit tests pass
- [ ] Integration tests pass (if applicable)
- [ ] E2E tests pass (if applicable)
- [ ] Manual testing steps

## Screenshots
(If frontend changes)
```

### Review Process

1. Author creates PR against `main`
2. CI pipeline runs automatically
3. At least one reviewer approval required
4. Reviewer checks: correctness, security, testing, conventions
5. Author addresses feedback
6. Reviewer approves and merges (squash merge preferred)

---

## Architecture Guidelines

### Adding Dependencies

- Python: Add to the appropriate `pyproject.toml` (service-level, not root, unless shared)
- Node.js: Add to the appropriate `package.json` with `pnpm add`
- Prefer well-maintained, license-compatible packages (Apache 2.0, MIT, BSD)
- Avoid adding dependencies for trivial operations

### Inter-Service Communication

- **Sync**: HTTP calls via the internal service URLs (for request/response patterns)
- **Async**: Redis Pub/Sub events (for fire-and-forget notifications)
- **Task Queue**: Celery with Redis broker (for long-running background jobs)
- **Streaming**: SSE for client-facing real-time updates; WebSocket for bidirectional

### Error Handling

```python
# Service layer: raise domain exceptions
class SequenceNotFoundError(Exception):
    pass

# Routes: convert to HTTP responses
@router.get("/sequences/{id}")
async def get_sequence(id: UUID):
    try:
        return await service.get(id)
    except SequenceNotFoundError:
        raise HTTPException(status_code=404, detail="Sequence not found")
```

### Logging

Use structured logging (structlog) with request context:

```python
import structlog

logger = structlog.get_logger()

async def process_dataset(dataset_id: UUID):
    logger.info("processing_dataset", dataset_id=str(dataset_id))
    # ... processing ...
    logger.info("dataset_processed", dataset_id=str(dataset_id), records=count)
```

---

## Adding a New Service

### 1. Create the Service Directory

```
services/my-service/
├── app/
│   ├── __init__.py
│   ├── main.py          # FastAPI app
│   ├── config.py         # Pydantic settings
│   ├── routes.py          # API endpoints
│   ├── service.py         # Business logic
│   └── schemas.py         # Request/response models
├── tests/
│   ├── __init__.py
│   ├── test_routes.py
│   └── test_service.py
└── pyproject.toml
```

### 2. Register in the Monorepo

Add to `pyproject.toml` workspace members:
```toml
[tool.uv.workspace]
members = ["services/*", ...]
```

### 3. Add Docker Compose Entry

Add to `docker-compose.yml`:
```yaml
my-service:
  build:
    context: .
    dockerfile: infrastructure/docker/Dockerfile.api
  ports:
    - "8020:8020"
  environment:
    - SERVICE_NAME=my-service
    - SERVICE_PORT=8020
  depends_on:
    postgres:
      condition: service_healthy
```

### 4. Add Kubernetes Manifests

Create `infrastructure/k8s/base/deployments/my-service.yaml` and corresponding service YAML.

### 5. Add to API Gateway

Add routing in `apps/api-gateway/dynamic.yml`:
```yaml
my-service:
  loadBalancer:
    servers:
      - url: "http://my-service:8020"
```

---

## Adding a New Agent

### 1. Create the Agent Directory

```
agents/my-agent/
├── agent.py              # LangGraph graph definition
├── state.py              # TypedDict state schema
├── tools.py              # Tool implementations
├── prompts.py            # System prompts
├── tests/
│   ├── __init__.py
│   └── test_agent.py
└── pyproject.toml
```

### 2. Define the State

```python
from typing import TypedDict, Optional

class MyAgentState(TypedDict):
    input_data: str
    results: dict
    status: str
    error: Optional[str]
```

### 3. Define the Graph

```python
from langgraph.graph import StateGraph, END

def build_graph():
    graph = StateGraph(MyAgentState)
    graph.add_node("process", process_node)
    graph.add_node("summarize", summarize_node)
    graph.add_edge("process", "summarize")
    graph.add_edge("summarize", END)
    graph.set_entry_point("process")
    return graph.compile()
```

### 4. Register with the Orchestrator

Add the agent type to `services/agent-orchestrator/app/config.py` and update the orchestrator's router to dispatch to it.

---

## Adding a New MCP Server

### 1. Create the MCP Server Directory

```
mcp-servers/my-tool/
├── server.py             # FastAPI MCP endpoint
├── tools.py              # Tool implementations
├── schemas.py            # Input/output Pydantic schemas
├── tests/
│   ├── __init__.py
│   └── test_tools.py
└── pyproject.toml
```

### 2. Implement Tools

```python
# tools.py
from pydantic import BaseModel, Field

class MyToolInput(BaseModel):
    query: str = Field(..., description="Search query")
    max_results: int = Field(default=10, ge=1, le=100)

class MyToolOutput(BaseModel):
    results: list[dict]
    total: int

async def my_tool(input: MyToolInput) -> MyToolOutput:
    # Implementation
    ...
```

### 3. Create the Server

```python
# server.py
from fastapi import FastAPI
app = FastAPI(title="My Tool MCP Server")

@app.post("/tools/my_tool")
async def invoke_my_tool(request: MCPToolCall) -> MCPToolResult:
    result = await my_tool(MyToolInput(**request.arguments))
    return MCPToolResult(content=result.model_dump())

@app.get("/tools")
async def list_tools():
    return [{"name": "my_tool", "description": "...", "input_schema": {...}}]
```

### 4. Register with the MCP Gateway

Add the server to `services/mcp-gateway/` configuration so it is discoverable by agents.

---

## Questions?

- Open a GitHub issue for bugs or feature requests
- Contact the engineering team on Slack (#deep-genome-dev)
- Review the [Architecture Guide](ARCHITECTURE.md) for system design context
