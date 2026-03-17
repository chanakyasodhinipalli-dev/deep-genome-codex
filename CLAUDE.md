# Deep Genome Research (Deep Genome Codex)

## What is this?
AI-native bioinformatics SaaS platform by AI.MeD Technologies. Modernizes the classic ExPASy portal architecture with agentic AI agents, MCP (Model Context Protocol) integration, and RAG-powered chatbots for proprietary genomic/proteomic datasets.

## Architecture Overview
- **Frontend:** Next.js 14+ (App Router), Mol* (3D structures), Plotly.js (charts), AG Grid (tables), Monaco Editor (sequence editing)
- **Backend:** FastAPI microservices on Kubernetes (EKS), gRPC internal / REST external
- **Agent Orchestration:** LangGraph (primary, stateful with PostgreSQL checkpointing) + CrewAI (role-based teams)
- **MCP Servers:** 3 tiers — bioinformatics tool servers, database access servers, proprietary data vault servers
- **Databases:** PostgreSQL 16 (relational, RLS multi-tenancy), Qdrant (vector embeddings), Elasticsearch (BM25 keyword search), Redis (cache/queues)
- **AI/ML Models:** Claude (LLM reasoning), ESM-2 650M (protein embeddings), Chai-1/Boltz-2/ESMFold (structure prediction), DNABERT-2 (DNA embeddings), Evo 2 (genomics), AlphaMissense/EVE (variant effect)
- **AI Serving:** NVIDIA Triton Inference Server on A100/H100 GPU nodes
- **Infrastructure:** Terraform IaC, ArgoCD GitOps, GitHub Actions CI/CD, Prometheus+Grafana monitoring

## Key Design Principles
1. **MCP is the connective tissue** — every bioinformatics tool is accessed via MCP servers (zero competitors do this)
2. **Agentic orchestration is the moat** — LangGraph agents plan, execute, iterate on research workflows
3. **Proprietary data never leaves tenant boundary** — MCP servers retrieve and return only necessary context
4. **Transparent AI reasoning** — every result includes reasoning trace, confidence scores, citations
5. **Progressive disclosure** — default views show AI-interpreted summaries; expanding reveals raw data

## 7 Specialized AI Agents
1. Research Orchestrator — central coordinator (LangGraph orchestrator-worker)
2. Sequence Analysis — BLAST, alignment, motif scanning via MCP
3. Structure Prediction — Chai-1, Boltz-2, ESMFold with quality assessment
4. Pathway Analysis — KEGG, Reactome, STRING, drug targets via MCP
5. Literature Mining — PubMed, bioRxiv RAG with hybrid retrieval
6. Variant Effect — AlphaMissense, EVE, ClinVar annotation
7. Report Generation — synthesize all results into publication-ready output

## Commands
- `make dev` — start local development stack (docker-compose)
- `make test` — run all tests
- `make lint` — run linters (ruff for Python, eslint for TypeScript)

## Implementation Plan
See IMPLEMENTATION_PLAN.md for the full 6-phase, 24-month roadmap.
