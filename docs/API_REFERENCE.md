# API Reference

REST API documentation for the Deep Genome Research platform.

---

## Table of Contents

- [Overview](#overview)
- [Authentication](#authentication)
- [Common Patterns](#common-patterns)
- [Auth Service (8001)](#auth-service)
- [Sequence Service (8002)](#sequence-service)
- [Structure Service (8003)](#structure-service)
- [Pathway Service (8004)](#pathway-service)
- [RAG Service (8005)](#rag-service)
- [Agent Orchestrator (8006)](#agent-orchestrator)
- [MCP Gateway (8007)](#mcp-gateway)
- [Dataset Service (8008)](#dataset-service)
- [Report Service (8009)](#report-service)
- [Notification Service (8010)](#notification-service)
- [Embedding Service (8011)](#embedding-service)
- [Admin Service (8015)](#admin-service)
- [Billing Service (8019)](#billing-service)
- [Error Codes](#error-codes)
- [Rate Limiting](#rate-limiting)

---

## Overview

### Base URL

| Environment | Base URL |
|-------------|----------|
| Local Development | `http://localhost:8080/api/v1` |
| Staging | `https://api.staging.deepgenome.aimed.ai/api/v1` |
| Production | `https://api.deepgenome.aimed.ai/api/v1` |

### API Gateway

All requests are routed through Traefik API Gateway which handles:
- TLS termination
- Rate limiting
- Authentication proxy
- Request routing to backend services

### OpenAPI Documentation

Each service exposes interactive Swagger UI documentation:
- Auth: `http://localhost:8001/docs`
- Sequence: `http://localhost:8002/docs`
- Structure: `http://localhost:8003/docs`
- (Pattern: `http://localhost:{port}/docs`)

---

## Authentication

### Obtaining a Token

All API requests require a Bearer token obtained via Auth0:

```bash
curl -X POST https://your-tenant.auth0.com/oauth/token \
  -H "Content-Type: application/json" \
  -d '{
    "client_id": "YOUR_CLIENT_ID",
    "client_secret": "YOUR_CLIENT_SECRET",
    "audience": "https://api.deepgenome.aimed.ai",
    "grant_type": "client_credentials"
  }'
```

### Using the Token

Include the token in all subsequent requests:

```bash
curl -X GET http://localhost:8080/api/v1/sequence/health \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H "X-Request-ID: unique-request-id"
```

### Request Headers

| Header | Required | Description |
|--------|----------|-------------|
| `Authorization` | Yes | `Bearer <token>` |
| `X-Request-ID` | Recommended | UUID for request tracing |
| `Content-Type` | Yes (POST/PUT) | `application/json` |

---

## Common Patterns

### Pagination

All list endpoints support pagination:

```
GET /api/v1/datasets?page=1&page_size=20
```

Response:
```json
{
  "items": [...],
  "total": 150,
  "page": 1,
  "page_size": 20,
  "pages": 8
}
```

### Error Response

All errors follow a consistent format:

```json
{
  "detail": "Human-readable error message",
  "error_code": "VALIDATION_ERROR",
  "request_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

### Health Check

Every service exposes a health endpoint:

```
GET /health
```

Response:
```json
{
  "status": "healthy",
  "service": "sequence",
  "version": "1.0.0",
  "timestamp": "2026-03-17T10:00:00Z"
}
```

---

## Auth Service

**Base**: `/api/v1/auth` (Port 8001)

### POST /login

Authenticate a user via Auth0 token exchange.

**Request:**
```json
{
  "token": "auth0-access-token"
}
```

**Response (200):**
```json
{
  "access_token": "jwt-token",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": "uuid",
    "email": "user@example.com",
    "name": "Jane Researcher",
    "role": "member",
    "org_id": "uuid"
  }
}
```

### POST /logout

Invalidate the current session.

### GET /me

Get the current authenticated user profile.

**Response (200):**
```json
{
  "id": "uuid",
  "email": "user@example.com",
  "name": "Jane Researcher",
  "role": "member",
  "org_id": "uuid",
  "created_at": "2026-01-15T10:00:00Z"
}
```

### PUT /me

Update user profile.

**Request:**
```json
{
  "name": "Dr. Jane Researcher",
  "bio": "Computational biologist"
}
```

### GET /organizations

List organizations the user belongs to.

### POST /organizations

Create a new organization.

**Request:**
```json
{
  "name": "Research Lab",
  "plan": "starter"
}
```

### GET /organizations/{org_id}/members

List members of an organization.

### POST /organizations/{org_id}/members

Invite a new member.

**Request:**
```json
{
  "email": "colleague@example.com",
  "role": "member"
}
```

### PUT /organizations/{org_id}/members/{user_id}/role

Change a member's role.

### DELETE /organizations/{org_id}/members/{user_id}

Remove a member from the organization.

---

## Sequence Service

**Base**: `/api/v1/sequence` (Port 8002)

### POST /search

Similarity search using vector embeddings.

**Request:**
```json
{
  "sequence": "MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH",
  "sequence_type": "protein",
  "top_k": 10,
  "min_score": 0.7
}
```

**Response (200):**
```json
{
  "results": [
    {
      "accession": "P69905",
      "name": "Hemoglobin subunit alpha",
      "organism": "Homo sapiens",
      "score": 0.98,
      "sequence": "MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH..."
    }
  ],
  "query_type": "protein",
  "embedding_model": "esm2_t33_650M"
}
```

### POST /blast

Submit an asynchronous BLAST search.

**Request:**
```json
{
  "sequence": "MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH",
  "program": "blastp",
  "database": "swissprot",
  "evalue": 0.001,
  "max_target_seqs": 50,
  "min_identity": 30
}
```

**Response (202):**
```json
{
  "job_id": "uuid",
  "status": "submitted",
  "message": "BLAST job submitted. Use GET /blast/{job_id} to check status."
}
```

### GET /blast/{job_id}

Check BLAST job status and retrieve results.

**Response (200) - Completed:**
```json
{
  "job_id": "uuid",
  "status": "completed",
  "results": {
    "hits": [
      {
        "accession": "P69905",
        "description": "Hemoglobin subunit alpha",
        "score": 285.0,
        "evalue": 2.1e-95,
        "identity": 100.0,
        "alignment_length": 142,
        "query_coverage": 100.0
      }
    ],
    "total_hits": 50,
    "database": "swissprot",
    "program": "blastp"
  }
}
```

### POST /validate

Validate a sequence.

**Request:**
```json
{
  "sequence": "MVLSPADKTNVKAAWGKVG"
}
```

**Response (200):**
```json
{
  "valid": true,
  "sequence_type": "protein",
  "length": 19,
  "ambiguous_count": 0,
  "warnings": []
}
```

### POST /annotate

Compute sequence annotations (molecular weight, pI, composition).

**Request:**
```json
{
  "sequence": "MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH",
  "sequence_type": "protein"
}
```

**Response (200):**
```json
{
  "sequence_type": "protein",
  "length": 50,
  "molecular_weight": 5494.23,
  "isoelectric_point": 8.72,
  "extinction_coefficient": 1490,
  "instability_index": 32.5,
  "aromaticity": 0.08,
  "amino_acid_composition": {
    "A": 0.14, "V": 0.06, "L": 0.08, "..."
  }
}
```

---

## Structure Service

**Base**: `/api/v1/structure` (Port 8003)

### POST /predict

Submit a structure prediction job.

**Request:**
```json
{
  "sequence": "MVLSPADKTNVKAAWGKVG...",
  "model": "esmfold",
  "options": {
    "num_recycles": 3
  }
}
```

**Response (202):**
```json
{
  "job_id": "uuid",
  "status": "queued",
  "model": "esmfold",
  "estimated_time_seconds": 30
}
```

### GET /predict/{job_id}

Check prediction status and retrieve results.

**Response (200) - Completed:**
```json
{
  "job_id": "uuid",
  "status": "completed",
  "model": "esmfold",
  "pdb_url": "https://s3.../structures/uuid.pdb",
  "quality_metrics": {
    "plddt_mean": 85.2,
    "plddt_per_residue": [92.1, 88.3, ...],
    "ptm": 0.72
  }
}
```

### GET /predict/{job_id}/pdb

Download the PDB file directly.

---

## Pathway Service

**Base**: `/api/v1/pathway` (Port 8004)

### POST /enrichment

Run pathway enrichment analysis.

**Request:**
```json
{
  "genes": ["BRCA1", "TP53", "EGFR", "KRAS", "PIK3CA"],
  "databases": ["kegg", "reactome"],
  "fdr_threshold": 0.05,
  "organism": "human"
}
```

**Response (200):**
```json
{
  "enriched_pathways": [
    {
      "pathway_id": "hsa05200",
      "name": "Pathways in cancer",
      "database": "kegg",
      "p_value": 1.2e-8,
      "fdr": 3.4e-7,
      "gene_count": 4,
      "matched_genes": ["TP53", "EGFR", "KRAS", "PIK3CA"]
    }
  ],
  "total_pathways": 15
}
```

### POST /interactions

Get protein-protein interactions from STRING.

**Request:**
```json
{
  "proteins": ["TP53", "MDM2", "CDKN2A"],
  "confidence_threshold": 0.7,
  "organism": 9606
}
```

### POST /drug-targets

Identify drug targets via Open Targets.

**Request:**
```json
{
  "genes": ["EGFR", "KRAS", "BRAF"],
  "min_phase": 2
}
```

---

## RAG Service

**Base**: `/api/v1/rag` (Port 8005)

### POST /chat

Send a message and receive a streaming response.

**Request:**
```json
{
  "message": "What are the known functions of the p53 protein?",
  "conversation_id": "uuid-or-null",
  "include_citations": true
}
```

**Response**: Server-Sent Events (SSE) stream:

```
data: {"type": "token", "content": "The p53 protein"}
data: {"type": "token", "content": " is a tumor suppressor..."}
data: {"type": "citation", "content": {"pmid": "12345678", "title": "..."}}
data: {"type": "done", "conversation_id": "uuid", "confidence": 0.92}
```

### GET /conversations

List user's conversation history.

### GET /conversations/{id}

Get full conversation with all messages and citations.

### DELETE /conversations/{id}

Delete a conversation.

### POST /conversations/{id}/feedback

Submit feedback on a response.

**Request:**
```json
{
  "message_id": "uuid",
  "rating": "positive",
  "comment": "Accurate and well-cited"
}
```

---

## Agent Orchestrator

**Base**: `/api/v1/agents` (Port 8006)

### POST /workflows

Create and start a new research workflow.

**Request:**
```json
{
  "question": "Analyze the BRCA1 protein: find similar sequences, predict structure, and identify known pathogenic variants",
  "project_id": "uuid"
}
```

**Response (202):**
```json
{
  "workflow_id": "uuid",
  "status": "planning",
  "created_at": "2026-03-17T10:00:00Z"
}
```

### GET /workflows/{id}

Get workflow status, progress, and results.

**Response (200):**
```json
{
  "workflow_id": "uuid",
  "status": "running",
  "question": "Analyze the BRCA1 protein...",
  "plan": [
    {"step": 1, "agent": "sequence-analysis", "status": "completed"},
    {"step": 2, "agent": "structure-prediction", "status": "running"},
    {"step": 3, "agent": "variant-effect", "status": "pending"}
  ],
  "agent_results": {
    "sequence-analysis": { "blast_hits": 50, "similar_count": 12 }
  },
  "node_statuses": {
    "planner": "completed",
    "sequence-analysis": "completed",
    "structure-prediction": "running",
    "variant-effect": "pending"
  },
  "reasoning_traces": [
    {
      "node": "planner",
      "reasoning": "User wants comprehensive BRCA1 analysis...",
      "timestamp": "2026-03-17T10:00:01Z"
    }
  ]
}
```

### GET /workflows/{id}/stream

WebSocket endpoint for real-time workflow progress updates.

### POST /workflows/{id}/approve

Approve a human-in-the-loop review request.

**Request:**
```json
{
  "approved": true,
  "comment": "Proceed with variant analysis"
}
```

### GET /workflows

List all workflows for the current user/project.

---

## MCP Gateway

**Base**: `/api/v1/mcp` (Port 8007)

### GET /servers

List all available MCP servers and their tools.

**Response (200):**
```json
{
  "servers": [
    {
      "name": "sequence-search",
      "status": "healthy",
      "tools": [
        {"name": "blast_search", "description": "Run BLAST similarity search"},
        {"name": "hmmer_search", "description": "Run HMMER domain scanning"},
        {"name": "foldseek_search", "description": "Run 3D structure similarity search"}
      ]
    }
  ]
}
```

### POST /tools/{server}/{tool}

Invoke a specific MCP tool.

**Request:**
```json
{
  "arguments": {
    "sequence": "MVLSPADKTNVKAAWGKVG...",
    "database": "swissprot"
  }
}
```

### GET /servers/{name}/health

Check the health of a specific MCP server.

---

## Dataset Service

**Base**: `/api/v1/datasets` (Port 8008)

### POST /upload

Request a presigned URL for direct upload.

**Request:**
```json
{
  "filename": "experiment_results.fasta",
  "content_type": "text/plain",
  "size_bytes": 1048576
}
```

**Response (200):**
```json
{
  "dataset_id": "uuid",
  "upload_url": "https://s3.../presigned-url",
  "expires_in": 3600
}
```

### POST /upload/{dataset_id}/complete

Mark upload as complete and trigger processing.

### GET /datasets

List all datasets in the organization.

### GET /datasets/{id}

Get dataset details and processing status.

### DELETE /datasets/{id}

Delete a dataset and all associated embeddings.

---

## Report Service

**Base**: `/api/v1/reports` (Port 8009)

### POST /generate

Generate a report from workflow results.

**Request:**
```json
{
  "workflow_id": "uuid",
  "template": "publication",
  "format": "pdf",
  "title": "BRCA1 Comprehensive Analysis Report"
}
```

### GET /reports/{id}

Get report metadata and status.

### GET /reports/{id}/download

Download the generated report file.

### GET /reports

List all reports in the project.

---

## Notification Service

**Base**: `/api/v1/notifications` (Port 8010)

### WebSocket /ws

Connect for real-time notifications.

```javascript
const ws = new WebSocket('ws://localhost:8010/ws?token=YOUR_TOKEN');
ws.onmessage = (event) => {
  const notification = JSON.parse(event.data);
  // { type: "workflow_complete", payload: { workflow_id: "uuid" } }
};
```

### GET /notifications

List recent notifications.

### PUT /notifications/{id}/read

Mark a notification as read.

---

## Embedding Service

**Base**: `/api/v1/embeddings` (Port 8011)

### POST /embed

Generate embeddings for a sequence.

**Request:**
```json
{
  "sequence": "MVLSPADKTNVKAAWGKVG...",
  "model": "esm2"
}
```

**Response (200):**
```json
{
  "embedding": [0.123, -0.456, ...],
  "model": "esm2_t33_650M",
  "dimensions": 1280
}
```

---

## Admin Service

**Base**: `/api/v1/admin` (Port 8015)

### GET /analytics

Get organization usage analytics.

### GET /users

List all users with activity data.

### GET /compliance/hipaa

Get HIPAA compliance status.

### GET /compliance/hitrust

Get HITRUST CSF compliance status.

### GET /audit-logs

Query audit logs with filters.

**Query Parameters:**
- `user_id` - Filter by user
- `action` - Filter by action type
- `resource_type` - Filter by resource
- `start_date` / `end_date` - Date range
- `risk_level` - Filter by risk (low, medium, high)

---

## Billing Service

**Base**: `/api/v1/billing` (Port 8019)

### POST /checkout

Create a Stripe checkout session.

**Request:**
```json
{
  "plan": "professional",
  "billing_period": "annual"
}
```

### GET /subscription

Get current subscription details.

### GET /credits

Get current credit balance and usage history.

### POST /webhook

Stripe webhook endpoint (server-to-server only).

---

## Error Codes

| HTTP Status | Error Code | Description |
|-------------|-----------|-------------|
| 400 | `VALIDATION_ERROR` | Invalid request parameters |
| 401 | `UNAUTHORIZED` | Missing or invalid authentication |
| 403 | `FORBIDDEN` | Insufficient permissions |
| 404 | `NOT_FOUND` | Resource not found |
| 409 | `CONFLICT` | Resource already exists |
| 413 | `PAYLOAD_TOO_LARGE` | File size exceeds limit |
| 422 | `UNPROCESSABLE_ENTITY` | Valid JSON but invalid data |
| 429 | `RATE_LIMITED` | Too many requests |
| 500 | `INTERNAL_ERROR` | Server error |
| 502 | `BAD_GATEWAY` | Upstream service unavailable |
| 503 | `SERVICE_UNAVAILABLE` | Service temporarily down |

---

## Rate Limiting

| Tier | Requests/min | Burst |
|------|-------------|-------|
| Academic | 60 | 10 |
| Starter | 300 | 50 |
| Professional | 1000 | 100 |
| Enterprise | Custom | Custom |

Rate limit headers are included in all responses:

```
X-RateLimit-Limit: 300
X-RateLimit-Remaining: 295
X-RateLimit-Reset: 1710000060
```

When rate limited, the API returns `429 Too Many Requests` with a `Retry-After` header.
