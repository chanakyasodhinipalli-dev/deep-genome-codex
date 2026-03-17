# Security Documentation

Security architecture, compliance frameworks, and security practices for Deep Genome Research.

---

## Table of Contents

- [Security Architecture](#security-architecture)
- [Authentication and Authorization](#authentication-and-authorization)
- [Multi-Tenant Data Isolation](#multi-tenant-data-isolation)
- [MCP Security](#mcp-security)
- [AI Safety](#ai-safety)
- [Network Security](#network-security)
- [Data Encryption](#data-encryption)
- [Audit Logging](#audit-logging)
- [Compliance Frameworks](#compliance-frameworks)
- [Vulnerability Management](#vulnerability-management)
- [Incident Response](#incident-response)
- [Security Checklist](#security-checklist)

---

## Security Architecture

### Defense in Depth

The platform implements seven layers of security:

```
Layer 1: Network         → Kubernetes NetworkPolicies, VPC isolation, WAF
Layer 2: Gateway         → Traefik rate limiting, TLS, CORS, authentication proxy
Layer 3: Authentication  → Auth0 JWT, JWKS validation, MFA, SSO (SAML/OIDC)
Layer 4: Authorization   → RBAC roles (owner/admin/member/viewer), per-endpoint checks
Layer 5: Application     → Input validation (Pydantic), request ID tracing, tenant context
Layer 6: Database        → PostgreSQL RLS policies, encrypted connections, query parameterization
Layer 7: Audit           → Immutable audit logs, data access tracking, breach notification
```

### Trust Boundaries

```
┌─────────────── External Boundary ───────────────────┐
│  Users → Auth0 → JWT Token                          │
│                                                      │
│  ┌─────────── Gateway Boundary ──────────────┐      │
│  │  Traefik → Rate Limit → Auth Proxy        │      │
│  │                                            │      │
│  │  ┌──────── Service Boundary ────────┐     │      │
│  │  │  FastAPI → RLS Context Setting    │     │      │
│  │  │                                   │     │      │
│  │  │  ┌──── Data Boundary ────────┐   │     │      │
│  │  │  │  PostgreSQL RLS Policies   │   │     │      │
│  │  │  │  org_id filter on ALL     │   │     │      │
│  │  │  │  tenant-scoped queries     │   │     │      │
│  │  │  └────────────────────────────┘   │     │      │
│  │  └───────────────────────────────────┘     │      │
│  └────────────────────────────────────────────┘      │
└──────────────────────────────────────────────────────┘
```

---

## Authentication and Authorization

### Authentication Flow

1. User authenticates via Auth0 (email/password, Google, GitHub, or enterprise SSO)
2. Auth0 issues a JWT containing user ID, email, roles, and organization claims
3. Every API request includes the JWT in the `Authorization: Bearer` header
4. FastAPI middleware validates the JWT using Auth0's JWKS endpoint (cached for 1 hour)
5. User context is extracted and injected into the request state

### JWT Token Structure

```json
{
  "sub": "auth0|user-id",
  "email": "user@example.com",
  "org_id": "uuid",
  "roles": ["member"],
  "permissions": ["read:datasets", "write:analyses"],
  "iat": 1710000000,
  "exp": 1710003600
}
```

### Role-Based Access Control (RBAC)

| Role | read:* | write:analyses | write:datasets | manage:users | manage:billing | manage:org |
|------|--------|---------------|----------------|-------------|---------------|-----------|
| viewer | Yes | No | No | No | No | No |
| member | Yes | Yes | Yes | No | No | No |
| admin | Yes | Yes | Yes | Yes | No | Yes |
| owner | Yes | Yes | Yes | Yes | Yes | Yes |

### Enterprise SSO

Supported protocols:
- **SAML 2.0** - For enterprise identity providers (Okta, Azure AD, OneLogin)
- **OpenID Connect** - For OAuth2-based identity providers
- **Just-in-Time Provisioning** - Automatic user creation on first SSO login

Configuration stored in `sso_connections` table with per-organization isolation.

### Session Security

- **Token expiry**: 1 hour (configurable)
- **Refresh tokens**: 7-day sliding window
- **MFA support**: TOTP, WebAuthn (via Auth0)
- **Session limits**: Configurable max concurrent sessions per user
- **IP allowlists**: Optional per-organization IP restrictions

---

## Multi-Tenant Data Isolation

### Row-Level Security (RLS)

Every tenant-scoped table enforces isolation at the database level:

```sql
-- Applied to all tenant tables (organizations, datasets, workflows, etc.)
ALTER TABLE datasets ENABLE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation ON datasets
  USING (org_id = current_setting('app.current_org_id')::uuid);
```

### Tenant Context Flow

```
Request → JWT Extraction → Middleware sets org_id:
  SET LOCAL app.current_org_id = 'tenant-uuid';
→ All subsequent queries automatically filtered by RLS
→ Even raw SQL cannot access other tenants' data
```

### Cross-Layer Isolation

| Layer | Mechanism |
|-------|-----------|
| PostgreSQL | Row-Level Security (RLS) policies on org_id |
| Qdrant | org_id filter in every vector search query |
| Elasticsearch | org_id filter in every keyword query |
| S3 | Object paths prefixed with org_id |
| Redis | Cache keys prefixed with org_id |
| Celery | Task metadata includes org_id |

### Tenant Isolation Verification

Automated security tests run on every deployment:

```bash
make verify-isolation
```

This script (`scripts/verify_tenant_isolation.py`):
1. Creates two test tenants
2. Inserts data for each tenant
3. Verifies cross-tenant queries return zero results
4. Verifies RLS policies are enabled on all tenant tables
5. Tests vector search isolation in Qdrant
6. Tests keyword search isolation in Elasticsearch

---

## MCP Security

### Sandbox Execution (`services/core/mcp_sandbox.py`)

All MCP tool invocations run within a security sandbox:

| Feature | Description |
|---------|-------------|
| **Circuit Breaker** | Opens after configurable failure threshold; prevents cascading failures |
| **Kill Switch** | Instantly disable any tool without redeployment |
| **Execution Timeout** | Configurable per-tool timeout (default: 30 seconds) |
| **Concurrency Limits** | Maximum simultaneous invocations per tool |
| **Input Sanitization** | All inputs validated against Pydantic schemas before execution |
| **Error Recording** | All failures logged with context for forensic analysis |

### Circuit Breaker States

```
CLOSED → (failures exceed threshold) → OPEN → (recovery timeout) → HALF_OPEN
  ↑                                                                     │
  └──────────────── (probe succeeds) ──────────────────────────────────┘
```

### Input Validation

Every MCP tool validates inputs via Pydantic schemas:
- Sequence length limits (prevent memory exhaustion)
- Character validation (prevent injection attacks)
- Parameter range checking (prevent resource abuse)
- File path sanitization (prevent path traversal)

---

## AI Safety

### Hallucination Guard (`services/core/hallucination_guard.py`)

Every AI-generated response passes through citation verification:

1. **Citation Extraction**: Identifies PMID, DOI, UniProt, ClinVar, bioRxiv references
2. **Citation Verification**: Cross-references against known databases
3. **Hallucination Detection**: Flags fabricated citations and unsupported claims
4. **Confidence Scoring**: Assigns confidence levels based on citation quality
5. **Human Review Flagging**: Routes low-confidence results for manual review

### Confidence Levels

| Level | Score | Meaning |
|-------|-------|---------|
| High | > 0.8 | Well-supported by verified citations |
| Medium | 0.5-0.8 | Partially supported, some citations unverified |
| Low | < 0.5 | Poorly supported, flagged for human review |

### Human-in-the-Loop

The orchestrator agent requires human approval for:
- Variant pathogenicity scoring (clinical impact)
- Queries containing: clinical, patient, diagnostic, treatment, drug
- Results below confidence threshold
- Destructive agent operations

### Provenance Tracking

Report generation tracks provenance for every factual claim:
- Source agent and tool that produced the data
- Original citation or database reference
- Confidence score at time of generation
- Timestamp and model version

---

## Network Security

### Kubernetes NetworkPolicies

```yaml
# Default deny all ingress
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
spec:
  podSelector: {}
  policyTypes:
    - Ingress
  ingress: []  # Deny all by default
```

Explicit allow rules for:
- Traefik → API services (ports 8001-8019)
- API services → PostgreSQL (5432)
- API services → Redis (6379)
- API services → Qdrant (6333)
- API services → Elasticsearch (9200)
- MCP gateway → MCP servers

### TLS

- **External**: TLS 1.3 enforced via Traefik / CloudFront
- **Internal**: mTLS between services (optional, via service mesh)
- **Database**: SSL required for PostgreSQL connections

### Security Headers

The Next.js middleware (`apps/web/src/middleware.ts`) sets:

| Header | Value |
|--------|-------|
| `Strict-Transport-Security` | `max-age=63072000; includeSubDomains; preload` |
| `X-Content-Type-Options` | `nosniff` |
| `X-Frame-Options` | `DENY` |
| `X-XSS-Protection` | `1; mode=block` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `Content-Security-Policy` | Nonce-based CSP (generated per request) |

### Rate Limiting

- **Gateway level**: Traefik rate limiting per client IP
- **Application level**: Token bucket rate limiter per organization
- **API level**: Per-endpoint rate limits based on plan tier

---

## Data Encryption

### Encryption at Rest

| Data Store | Encryption Method |
|------------|------------------|
| PostgreSQL (RDS) | AWS KMS (AES-256) |
| S3 Objects | SSE-S3 or SSE-KMS |
| Qdrant Volumes | EBS encryption (AES-256) |
| Elasticsearch | EBS encryption (AES-256) |
| Redis (ElastiCache) | At-rest encryption enabled |

### Encryption in Transit

| Connection | Protocol |
|-----------|----------|
| Client → Gateway | TLS 1.3 |
| Gateway → Services | Internal TLS / mTLS |
| Services → PostgreSQL | SSL required |
| Services → Redis | TLS enabled |
| Services → S3 | HTTPS |

### HIPAA-Specific Encryption

When HIPAA mode is enabled:
- PHI data encrypted with customer-managed KMS keys
- Additional field-level encryption for sensitive columns
- Encryption key rotation on configurable schedule
- BAA (Business Associate Agreement) template management

---

## Audit Logging

### Audit Log Schema

Every data access and security event is logged to the `audit_logs` table:

```sql
CREATE TABLE audit_logs (
    id UUID PRIMARY KEY,
    timestamp TIMESTAMPTZ NOT NULL,
    user_id UUID,
    org_id UUID,
    action VARCHAR(100),       -- 'dataset.read', 'workflow.create', 'user.login'
    resource_type VARCHAR(50),  -- 'dataset', 'workflow', 'report'
    resource_id UUID,
    ip_address INET,
    user_agent TEXT,
    geo_location JSONB,
    risk_level VARCHAR(20),     -- 'low', 'medium', 'high'
    category VARCHAR(50),       -- 'data_access', 'authentication', 'admin'
    outcome VARCHAR(20),        -- 'success', 'failure', 'denied'
    details JSONB               -- Additional context
);
```

### Logged Events

| Category | Events |
|----------|--------|
| Authentication | Login, logout, MFA challenge, SSO, failed attempts |
| Data Access | Dataset read/write, search queries, report access |
| Admin Actions | User management, role changes, SSO configuration |
| AI Operations | Agent execution, MCP tool invocations, chat queries |
| Security | Rate limit hits, RLS violations, suspicious patterns |

### Log Retention

- **Active database**: 90 days
- **S3 archive**: 7 years (compliance requirement)
- **Immutable**: Audit logs cannot be modified or deleted

---

## Compliance Frameworks

### SOC 2 Type 2

Evidence collection for:
- Access controls (RBAC, SSO, MFA)
- Encryption (at rest, in transit)
- Monitoring and alerting
- Incident response procedures
- Change management (CI/CD, code review)

### HIPAA

When HIPAA mode is enabled (`HIPAA_MODE=true`):
- PHI encryption with customer-managed keys
- Enhanced audit logging for all PHI access
- BAA template management
- Minimum necessary access enforcement
- Breach notification tracking (72-hour window)

### HITRUST CSF

Coverage across 72 controls including:
- Access control
- Audit logging and monitoring
- Configuration management
- Data protection and privacy
- Incident management
- Risk management
- Vulnerability management

---

## Vulnerability Management

### Automated Scanning

| Tool | Target | Frequency |
|------|--------|-----------|
| **Trivy** | Container images | Every CI build |
| **Gitleaks** | Source code secrets | Every commit (pre-commit + CI) |
| **Dependabot** | Dependency CVEs | Daily |
| **CodeQL / Snyk** | SAST (static analysis) | Every PR |
| **OWASP ZAP** | DAST (dynamic analysis) | Weekly |

### CI Security Pipeline (`.github/workflows/security-scan.yml`)

```
Push → Gitleaks (secret scanning)
     → Trivy (container vulnerability scan, CRITICAL+HIGH)
     → CodeQL (SAST)
     → OWASP ZAP (DAST, staging only)
     → Dependabot (dependency audit)
```

### Patch Policy

| Severity | SLA |
|----------|-----|
| Critical | 24 hours |
| High | 7 days |
| Medium | 30 days |
| Low | Next release |

---

## Incident Response

### Severity Levels

| Level | Definition | Response Time | Escalation |
|-------|-----------|--------------|------------|
| SEV-1 | Complete service outage | 15 minutes | VP Engineering |
| SEV-2 | Degraded service, data at risk | 1 hour | Engineering Lead |
| SEV-3 | Minor impact, no data risk | 4 hours | On-call engineer |

### Response Procedures

1. **Detect**: Automated alerting via Prometheus/AlertManager
2. **Triage**: On-call engineer assesses severity
3. **Contain**: Isolate affected systems (kill switches, traffic drain)
4. **Investigate**: Review audit logs, traces, and metrics
5. **Remediate**: Apply fix, verify resolution
6. **Communicate**: Notify affected customers (for SEV-1/2)
7. **Post-mortem**: Document root cause and preventive measures

### Breach Notification

For HIPAA-regulated customers:
- Breach assessment within 24 hours
- Customer notification within 72 hours
- HHS notification as required
- Tracked in `breach_notifications` table

---

## Security Checklist

### Per-Sprint Checklist

- [ ] No secrets in code (gitleaks clean)
- [ ] All new endpoints have authentication and authorization
- [ ] Input validation on all user inputs (Pydantic schemas)
- [ ] SQL injection prevention (parameterized queries via SQLAlchemy)
- [ ] XSS prevention (CSP headers, input sanitization)
- [ ] Rate limiting configured on new endpoints
- [ ] Audit logging for new data access patterns
- [ ] Tenant isolation verified for new queries
- [ ] Container images scanned (Trivy, no CRITICAL/HIGH CVEs)
- [ ] Dependencies up to date (Dependabot alerts resolved)

### Pre-Production Checklist

- [ ] Penetration testing completed
- [ ] All OWASP Top 10 mitigations verified
- [ ] RLS policies enabled on all tenant-scoped tables
- [ ] Encryption at rest and in transit configured
- [ ] Backup and restore procedures tested
- [ ] Incident response runbook reviewed
- [ ] Security headers verified
- [ ] Rate limiting load tested
- [ ] SSO configuration tested
- [ ] Audit log completeness verified
