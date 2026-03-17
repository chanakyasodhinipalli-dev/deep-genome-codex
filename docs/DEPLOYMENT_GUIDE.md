# Deployment Guide

Production deployment procedures for the Deep Genome Research platform.

---

## Table of Contents

- [Deployment Environments](#deployment-environments)
- [Prerequisites](#prerequisites)
- [Infrastructure Provisioning](#infrastructure-provisioning)
- [Container Images](#container-images)
- [Kubernetes Deployment](#kubernetes-deployment)
- [Database Migrations](#database-migrations)
- [Staging Deployment](#staging-deployment)
- [Production Deployment](#production-deployment)
- [Customer VPC Deployment](#customer-vpc-deployment)
- [GPU Infrastructure](#gpu-infrastructure)
- [Monitoring Setup](#monitoring-setup)
- [Backup and Disaster Recovery](#backup-and-disaster-recovery)
- [Scaling Guide](#scaling-guide)
- [Rollback Procedures](#rollback-procedures)

---

## Deployment Environments

| Environment | Purpose | Deployment Method | URL |
|-------------|---------|-------------------|-----|
| **Development** | Local development | Docker Compose | localhost:3000 |
| **Staging** | Pre-production testing | ArgoCD auto-sync | staging.deepgenome.aimed.ai |
| **Production** | Live service | ArgoCD manual sync (canary) | deepgenome.aimed.ai |
| **Customer VPC** | Enterprise self-hosted | Helm chart | customer-defined |

---

## Prerequisites

### Tools Required

| Tool | Version | Purpose |
|------|---------|---------|
| AWS CLI | 2.x | AWS resource management |
| Terraform | 1.7+ | Infrastructure provisioning |
| kubectl | 1.31+ | Kubernetes cluster management |
| Helm | 3.x | Kubernetes package management |
| ArgoCD CLI | 2.x | GitOps deployment management |
| Docker | 24+ | Container image building |

### AWS Permissions

The deploying IAM role requires:
- EKS cluster admin access
- ECR push permissions
- RDS admin access
- S3 bucket management
- IAM role creation (for IRSA)

---

## Infrastructure Provisioning

### Terraform Setup

The infrastructure is defined in `infrastructure/terraform/` with 15 modules:

```bash
# Initialize Terraform
cd infrastructure/terraform/environments/production
terraform init

# Review planned changes
terraform plan -out=tfplan

# Apply infrastructure changes
terraform apply tfplan
```

### Module Dependency Order

```
1. VPC / Networking (implicit via EKS module)
2. EKS Cluster
3. RDS (Aurora PostgreSQL)
4. Redis (ElastiCache)
5. Elasticsearch
6. Qdrant (on EKS)
7. S3 Buckets
8. GPU Node Groups
9. CloudFront CDN
10. Backup Configuration
11. Multi-Region (optional)
```

### Environment-Specific Configuration

Each environment has its own variable file:

```
infrastructure/terraform/environments/
├── dev/
│   ├── main.tf
│   ├── variables.tf
│   └── terraform.tfvars
├── staging/
│   ├── main.tf
│   ├── variables.tf
│   └── terraform.tfvars
└── production/
    ├── main.tf
    ├── variables.tf
    └── terraform.tfvars
```

Key production settings:
- `db_instance_class`: `db.r6g.2xlarge` (Multi-AZ)
- `eks_cluster_version`: `1.31`
- `gpu_instance_type`: `p4d.24xlarge` (A100) or `p5.48xlarge` (H100)

---

## Container Images

### Building Images

Three Dockerfiles are provided:

| Dockerfile | Purpose | Base Image |
|-----------|---------|------------|
| `Dockerfile.api` | Backend FastAPI services | python:3.12-slim |
| `Dockerfile.web` | Next.js frontend | node:20-alpine |
| `Dockerfile.gpu` | GPU-enabled services | nvcr.io/nvidia/tritonserver |

```bash
# Build all images
make build

# Build individual images
docker build -f infrastructure/docker/Dockerfile.api -t dgr-api:latest .
docker build -f infrastructure/docker/Dockerfile.web -t dgr-web:latest .
docker build -f infrastructure/docker/Dockerfile.gpu -t dgr-gpu:latest .
```

### Image Registry

Images are pushed to GitHub Container Registry (GHCR):

```bash
# Tag and push
docker tag dgr-api:latest ghcr.io/aimed-ai/dgr-api:v1.0.0
docker push ghcr.io/aimed-ai/dgr-api:v1.0.0
```

CI/CD pipelines automatically tag images with:
- Git SHA (`sha-abc1234`)
- Branch name (`main`, `staging`)
- Version tag (`v1.0.0`)

---

## Kubernetes Deployment

### Namespace Setup

```bash
kubectl apply -f infrastructure/k8s/base/namespace.yaml
```

### Kustomize Structure

```
infrastructure/k8s/
├── base/
│   ├── namespace.yaml
│   ├── configmap.yaml
│   ├── deployments/
│   │   ├── auth.yaml
│   │   ├── sequence.yaml
│   │   ├── structure.yaml
│   │   ├── pathway.yaml
│   │   ├── rag.yaml
│   │   ├── agent-orchestrator.yaml
│   │   ├── mcp-gateway.yaml
│   │   ├── dataset.yaml
│   │   ├── report.yaml
│   │   ├── notification.yaml
│   │   ├── embedding.yaml
│   │   ├── web.yaml
│   │   └── [more services]
│   └── services/
│       └── [corresponding service YAMLs]
├── overlays/
│   ├── dev/
│   │   └── kustomization.yaml    # 1 replica, debug logging
│   ├── staging/
│   │   └── kustomization.yaml    # 2 replicas, info logging
│   └── production/
│       └── kustomization.yaml    # 3+ replicas, warn logging, resource limits
```

### Manual Deployment

```bash
# Apply staging overlay
kubectl apply -k infrastructure/k8s/overlays/staging

# Verify deployments
kubectl get deployments -n deep-genome

# Check pod status
kubectl get pods -n deep-genome
```

---

## Database Migrations

### Running Migrations

```bash
# Against staging
DATABASE_URL=postgresql+asyncpg://user:pass@staging-db:5432/deep_genome \
  uv run alembic upgrade head

# Via Makefile (uses .env)
make migrate
```

### Migration Versions

| Version | Phase | Description |
|---------|-------|-------------|
| 001 | Phase 1 | Core tables, RLS policies, organizations, users, projects |
| 002 | Phase 2 | Workflow DAG, reasoning traces, structure predictions |
| 003 | Phase 3 | SSO, audit logging, security policies, API keys |
| 004 | Phase 4 | Advanced AI features, admin console, collaboration |
| 005 | Phase 5 | Billing, marketplace, partners, subscriptions |
| 006 | Phase 6 | HITRUST, federated learning, clinical trials |

### Pre-Migration Checklist

1. Backup the database (automated daily, or trigger manual backup)
2. Test the migration against a staging database copy
3. Ensure no active long-running queries
4. Schedule during maintenance window for production

### Rollback a Migration

```bash
# Downgrade one version
uv run alembic downgrade -1

# Downgrade to a specific version
uv run alembic downgrade 003
```

---

## Staging Deployment

### Automated (CI/CD)

Pushing to the `main` branch triggers the `cd-staging.yml` workflow:

1. **Build**: Docker images are built and pushed to GHCR
2. **Deploy**: Kustomize overlay is updated with new image tags
3. **Sync**: ArgoCD auto-syncs the staging application
4. **Verify**: Smoke tests run against all service health endpoints

### ArgoCD Configuration

```yaml
# infrastructure/k8s/argocd/application.yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: deep-genome-staging
spec:
  source:
    path: infrastructure/k8s/overlays/staging
    repoURL: https://github.com/AIMeD-ai/deep-genome-codex
    targetRevision: main
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
    retry:
      limit: 5
```

---

## Production Deployment

### Trigger Methods

1. **Git Tag**: Push a tag matching `v*` (e.g., `v1.2.0`)
2. **Manual**: GitHub Actions workflow dispatch (requires typing `deploy-production`)

### Canary Deployment Process

The `cd-production.yml` workflow executes:

1. **Image Promotion**: Tag staging images with production version
2. **Canary Phase 1**: Deploy to 5% of traffic
3. **Health Check**: Verify metrics and error rates
4. **Canary Phase 2**: Expand to 25% of traffic
5. **Health Check**: Verify metrics again
6. **Full Rollout**: Expand to 100% of traffic
7. **Verification**: All services pass health checks

### Production ArgoCD Configuration

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: deep-genome-production
spec:
  source:
    path: infrastructure/k8s/overlays/production
    targetRevision: main
  syncPolicy:
    automated: null  # Manual sync required
    retry:
      limit: 3
```

### Production Deployment Checklist

- [ ] All staging tests pass
- [ ] Database migration tested on staging
- [ ] Changelog reviewed and approved
- [ ] On-call engineer informed
- [ ] Monitoring dashboards open
- [ ] Rollback plan confirmed

---

## Customer VPC Deployment

For enterprise customers requiring self-hosted deployments.

### Helm Chart Installation

```bash
# Add the Helm repository
helm repo add deep-genome https://charts.aimed.ai

# Install with custom values
helm install deep-genome deep-genome/deep-genome \
  --namespace deep-genome \
  --create-namespace \
  -f customer-values.yaml
```

### Customer Values Configuration

```yaml
# customer-values.yaml
global:
  environment: production
  domain: deepgenome.customer.com

auth:
  auth0Domain: customer-tenant.auth0.com
  auth0ClientId: customer-client-id

database:
  host: customer-rds-endpoint.amazonaws.com
  name: deep_genome

redis:
  host: customer-elasticache.amazonaws.com

gpu:
  enabled: true
  nodeSelector:
    nvidia.com/gpu.product: A100-SXM4-80GB
  tolerations:
    - key: nvidia.com/gpu
      operator: Exists
      effect: NoSchedule

ingress:
  enabled: true
  className: nginx
  tls:
    - secretName: deepgenome-tls
      hosts:
        - deepgenome.customer.com

hipaa:
  enabled: true
  encryptionKey: customer-managed-kms-key
```

### Terraform for Customer VPC

```bash
# Plan customer VPC infrastructure
make terraform-plan-vpc

# This provisions:
# - VPC with private subnets
# - EKS cluster
# - RDS (encrypted, Multi-AZ)
# - S3 (encrypted, versioned)
# - GPU node group (optional)
```

---

## GPU Infrastructure

### Node Pool Configuration

```yaml
# GPU node group (Terraform)
gpu_instance_types:
  - p4d.24xlarge     # 8x A100 40GB
  - p4de.24xlarge    # 8x A100 80GB
  - p5.48xlarge      # 8x H100 80GB

min_size: 0           # Scale to zero when idle
max_size: 4           # Auto-scale based on demand
```

### KEDA Autoscaling

GPU pods scale based on:
- Celery queue depth (pending structure prediction jobs)
- GPU memory utilization
- Request latency thresholds

### Cost Optimization

- **Spot instances**: 60-80% cost reduction for non-critical workloads
- **Scale-to-zero**: GPU nodes shut down when idle
- **Budget alerts**: Per-organization GPU cost tracking with configurable thresholds
- **Provider fallback**: Automatic failover between AWS, CoreWeave, Lambda Labs

---

## Monitoring Setup

### Prometheus

Scrape configuration is defined in `infrastructure/docker/prometheus.yml`:
- All FastAPI services expose `/metrics` endpoint
- Scrape interval: 15 seconds
- Alert rules defined in `alerting-rules.yml`

### Grafana Dashboards

Pre-built dashboards in `infrastructure/docker/grafana-dashboards/`:
- **API Overview**: Request rates, latencies, error rates per service
- **GPU Utilization**: GPU memory, compute usage, cost tracking
- **Agent Performance**: Execution time, success rates, token usage
- **Database Health**: Connection pool, query performance, replication lag

### Alerting

Alert rules configured in `infrastructure/docker/alerting-rules.yml`:

| Alert | Condition | Severity |
|-------|-----------|----------|
| High API Latency | p95 > 5s for 5 min | Warning |
| Service Down | Health check fails for 2 min | Critical |
| GPU OOM | Memory usage > 90% | Warning |
| Database Connection Pool | Available < 10% | Warning |
| Error Rate Spike | 5xx rate > 5% for 5 min | Critical |

Notifications route to:
- **Slack** for warning-level alerts
- **PagerDuty/OpsGenie** for critical alerts

---

## Backup and Disaster Recovery

### Automated Backups

| Data Store | Strategy | Retention | RPO |
|------------|----------|-----------|-----|
| PostgreSQL | RDS automated snapshots | 30 days | 5 minutes |
| Qdrant | Scheduled snapshots | 7 days | 1 hour |
| Elasticsearch | Index snapshots to S3 | 14 days | 1 hour |
| S3 Objects | Versioning + cross-region replication | Indefinite | Real-time |

### Cross-Region Replication

For production environments:
- Aurora Global Database (read replicas in secondary region)
- S3 cross-region replication
- CloudFront for global CDN

### Disaster Recovery Testing

```bash
# Verify backup integrity
make backup-verify

# Test full restore procedure
make backup-restore-test
```

### RTO/RPO Targets

| Severity | RTO | RPO |
|----------|-----|-----|
| SEV-1 (Complete outage) | 1 hour | 5 minutes |
| SEV-2 (Degraded service) | 4 hours | 1 hour |
| SEV-3 (Minor impact) | 24 hours | 24 hours |

For full DR procedures, see `infrastructure/dr-runbook.md`.

---

## Scaling Guide

### Horizontal Scaling

All services support horizontal pod autoscaling (HPA):

```yaml
# infrastructure/helm/deep-genome/templates/hpa.yaml
minReplicas: 2
maxReplicas: 20
targetCPUUtilizationPercentage: 70
```

### Vertical Scaling

| Service Category | Recommended Resources |
|-----------------|----------------------|
| API Services | 0.5-2 CPU, 512Mi-2Gi RAM |
| Agent Orchestrator | 1-4 CPU, 2-8Gi RAM |
| Embedding Service | 2-8 CPU, 4-16Gi RAM (or GPU) |
| Structure Prediction | GPU required (A100 40-80GB) |
| Celery Workers | 1-4 CPU, 2-8Gi RAM |

### Database Scaling

- **PostgreSQL**: Vertical scaling (db.r6g.large → 2xlarge → 4xlarge) + read replicas
- **Qdrant**: Horizontal scaling with sharding
- **Elasticsearch**: Add data nodes for storage, coordinating nodes for queries
- **Redis**: ElastiCache cluster mode for sharding

---

## Rollback Procedures

### ArgoCD Rollback

```bash
# View deployment history
argocd app history deep-genome-production

# Rollback to previous version
argocd app rollback deep-genome-production <revision>

# Sync to a specific commit
argocd app sync deep-genome-production --revision <git-sha>
```

### Kubernetes Rollback

```bash
# View rollout history
kubectl rollout history deployment/auth -n deep-genome

# Rollback to previous revision
kubectl rollout undo deployment/auth -n deep-genome

# Rollback to specific revision
kubectl rollout undo deployment/auth -n deep-genome --to-revision=3
```

### Database Rollback

```bash
# Downgrade one migration
uv run alembic downgrade -1

# Restore from RDS snapshot (via AWS Console or CLI)
aws rds restore-db-instance-from-db-snapshot \
  --db-instance-identifier dgr-restored \
  --db-snapshot-identifier rds:dgr-prod-2026-03-17
```

### Emergency Procedures

1. **Kill switch**: Disable specific MCP tools via admin API without redeployment
2. **Circuit breaker**: Automatically opens on repeated failures
3. **Traffic drain**: Redirect traffic away from unhealthy pods
4. **Full rollback**: ArgoCD sync to last known good revision
