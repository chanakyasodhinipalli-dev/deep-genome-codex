"""HITRUST CSF compliance service business logic."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from fastapi import HTTPException, status
from sqlalchemy import DateTime, Float, Integer, String, Text, Uuid, func, select, update
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from services.core.database import Base

from .config import HITRUSTSettings
from .schemas import (
    AssessmentCreate,
    AssessmentListResponse,
    AssessmentResponse,
    AssessmentUpdate,
    ComplianceDashboard,
    ControlMappingListResponse,
    ControlMappingResponse,
    ControlMappingUpdate,
    ControlsByStatus,
    DomainSummary,
    EvidenceCollectionRequest,
    EvidenceCollectionResponse,
    EvidenceType,
    GapAnalysisEntry,
    GapAnalysisResponse,
    GapSeverity,
    HITRUSTComplianceReport,
    HITRUSTControlStatus,
    MaturityDistribution,
    MaturityLevel,
    RemediationPlanEntry,
    RemediationPlanResponse,
    ReportSection,
)

logger = structlog.get_logger(__name__)


# ── ORM Models ────────────────────────────────────────────────────────


class HITRUSTAssessment(Base):
    """A HITRUST CSF assessment for an organization."""

    __tablename__ = "hitrust_assessments"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    assessment_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    csf_version: Mapped[str] = mapped_column(String(20), nullable=False, default="11.3")
    assessor_org: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    assessor_contact_email: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    scope_description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    facility_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    target_certification_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    certification_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    expiry_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )


class HITRUSTControlMapping(Base):
    """A single control mapping within a HITRUST assessment."""

    __tablename__ = "hitrust_control_mappings"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    domain_id: Mapped[str] = mapped_column(String(10), nullable=False)
    domain_name: Mapped[str] = mapped_column(String(200), nullable=False)
    control_ref: Mapped[str] = mapped_column(String(50), nullable=False)
    control_name: Mapped[str] = mapped_column(String(500), nullable=False)
    control_objective: Mapped[str] = mapped_column(Text, nullable=False)
    implementation_group: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="not_assessed")
    maturity_level: Mapped[str | None] = mapped_column(String(30), nullable=True)
    implementation_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_artifacts: Mapped[list[dict] | None] = mapped_column(JSONB, nullable=True)
    remediation_deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    assigned_to: Mapped[str | None] = mapped_column(String(320), nullable=True)
    risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )


class HITRUSTEvidenceRecord(Base):
    """An evidence artifact collected for a control mapping."""

    __tablename__ = "hitrust_evidence_records"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4,
    )
    control_mapping_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True,
    )
    evidence_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source_system: Mapped[str] = mapped_column(String(200), nullable=False, default="platform")
    description: Mapped[str] = mapped_column(Text, nullable=False)
    collector_email: Mapped[str] = mapped_column(String(320), nullable=False)
    artifact_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    collection_status: Mapped[str] = mapped_column(String(30), nullable=False, default="collected")
    validation_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending_review")
    auto_collected: Mapped[bool] = mapped_column(nullable=False, default=False)
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )


# ── HITRUST CSF v11.3 Domain Definitions ─────────────────────────────

HITRUST_CSF_DOMAINS: list[dict[str, Any]] = [
    {
        "domain_id": "01",
        "domain_name": "Information Protection Program",
        "controls": [
            {"ref": "01.a", "name": "Information Security Policy Document", "objective": "Establish, publish, and communicate an information security policy approved by management to all employees and relevant external parties."},
            {"ref": "01.b", "name": "Review of the Information Security Policy", "objective": "Review the information security policy at planned intervals or when significant changes occur to ensure its continuing suitability, adequacy, and effectiveness."},
            {"ref": "01.c", "name": "Information Security Roles and Responsibilities", "objective": "Define and allocate information security responsibilities to ensure accountability for security functions across the organization."},
            {"ref": "01.d", "name": "Authorization Process for Information Assets", "objective": "Define and implement a management authorization process for new information processing facilities and assets."},
        ],
    },
    {
        "domain_id": "02",
        "domain_name": "Endpoint Protection",
        "controls": [
            {"ref": "02.a", "name": "Malware Protection Controls", "objective": "Implement and maintain detection, prevention, and recovery controls for protection against malware on all endpoints."},
            {"ref": "02.b", "name": "Endpoint Detection and Response", "objective": "Deploy endpoint detection and response (EDR) solutions on all managed endpoints with centralized monitoring and alerting."},
            {"ref": "02.c", "name": "Endpoint Hardening Standards", "objective": "Establish and enforce endpoint hardening standards including OS configuration, application whitelisting, and removal of unnecessary services."},
            {"ref": "02.d", "name": "Patch Management for Endpoints", "objective": "Maintain a systematic patch management process ensuring all endpoints receive critical security patches within defined SLAs."},
        ],
    },
    {
        "domain_id": "03",
        "domain_name": "Portable Media Security",
        "controls": [
            {"ref": "03.a", "name": "Removable Media Policy", "objective": "Establish a policy governing the use of removable media and enforce controls to prevent unauthorized data transfer."},
            {"ref": "03.b", "name": "Media Encryption Requirements", "objective": "Require encryption of all sensitive data stored on portable media using FIPS 140-2 validated cryptographic modules."},
            {"ref": "03.c", "name": "Media Disposal and Sanitization", "objective": "Implement secure disposal and sanitization procedures for media containing sensitive data per NIST SP 800-88 guidelines."},
        ],
    },
    {
        "domain_id": "04",
        "domain_name": "Mobile Device Security",
        "controls": [
            {"ref": "04.a", "name": "Mobile Device Management Policy", "objective": "Establish and enforce a mobile device management policy covering enrollment, configuration, and decommissioning of mobile devices."},
            {"ref": "04.b", "name": "Mobile Application Security", "objective": "Implement controls to manage mobile application deployment, ensuring only approved applications access organizational data."},
            {"ref": "04.c", "name": "Mobile Device Encryption", "objective": "Require full-device encryption and remote wipe capabilities on all mobile devices accessing organizational systems."},
        ],
    },
    {
        "domain_id": "05",
        "domain_name": "Wireless Security",
        "controls": [
            {"ref": "05.a", "name": "Wireless Network Access Controls", "objective": "Implement and maintain secure wireless network configurations using WPA3 or equivalent encryption and authentication standards."},
            {"ref": "05.b", "name": "Rogue Wireless Device Detection", "objective": "Deploy wireless intrusion detection/prevention systems to identify and mitigate unauthorized wireless access points."},
            {"ref": "05.c", "name": "Wireless Network Segmentation", "objective": "Segregate wireless networks from wired production networks and sensitive data segments using firewalls and VLANs."},
        ],
    },
    {
        "domain_id": "06",
        "domain_name": "Configuration Management",
        "controls": [
            {"ref": "06.a", "name": "Baseline Configuration Standards", "objective": "Establish and maintain documented baseline configurations for all information system components using industry-recognized hardening guides."},
            {"ref": "06.b", "name": "Configuration Change Control", "objective": "Implement a formal change management process for all configuration changes with approval, testing, and rollback procedures."},
            {"ref": "06.c", "name": "Configuration Monitoring and Drift Detection", "objective": "Continuously monitor system configurations against baselines and alert on unauthorized changes or configuration drift."},
            {"ref": "06.d", "name": "Infrastructure as Code Security", "objective": "Enforce security controls in infrastructure-as-code templates and scan for misconfigurations before deployment."},
        ],
    },
    {
        "domain_id": "07",
        "domain_name": "Vulnerability Management",
        "controls": [
            {"ref": "07.a", "name": "Vulnerability Scanning Program", "objective": "Conduct regular automated vulnerability scans of all systems and applications on at least a monthly basis with risk-based prioritization."},
            {"ref": "07.b", "name": "Vulnerability Remediation SLAs", "objective": "Define and enforce remediation timelines based on vulnerability severity: critical within 48 hours, high within 7 days, medium within 30 days."},
            {"ref": "07.c", "name": "Penetration Testing", "objective": "Perform annual penetration testing by qualified assessors covering external, internal, and application-layer attack surfaces."},
            {"ref": "07.d", "name": "Threat Intelligence Integration", "objective": "Integrate threat intelligence feeds into vulnerability management to prioritize patching of actively exploited vulnerabilities."},
        ],
    },
    {
        "domain_id": "08",
        "domain_name": "Network Protection",
        "controls": [
            {"ref": "08.a", "name": "Network Segmentation Controls", "objective": "Implement network segmentation to isolate sensitive data environments, production systems, and development/test networks."},
            {"ref": "08.b", "name": "Firewall and Network Access Rules", "objective": "Maintain documented firewall rulesets with deny-by-default policies, regular reviews, and automated compliance checking."},
            {"ref": "08.c", "name": "Intrusion Detection and Prevention", "objective": "Deploy network-based intrusion detection and prevention systems (IDS/IPS) at critical network boundaries with real-time alerting."},
            {"ref": "08.d", "name": "DDoS Protection", "objective": "Implement distributed denial-of-service protection mechanisms for all internet-facing services and critical infrastructure."},
            {"ref": "08.e", "name": "Network Traffic Monitoring", "objective": "Monitor and log all network traffic to and from sensitive environments with anomaly detection and automated threat response."},
        ],
    },
    {
        "domain_id": "09",
        "domain_name": "Transmission Protection",
        "controls": [
            {"ref": "09.a", "name": "Encryption in Transit", "objective": "Encrypt all data in transit using TLS 1.2 or higher with strong cipher suites for all internal and external communications."},
            {"ref": "09.b", "name": "Certificate Management", "objective": "Maintain a certificate lifecycle management program including automated renewal, revocation monitoring, and certificate transparency logging."},
            {"ref": "09.c", "name": "Secure API Communications", "objective": "Enforce mutual TLS (mTLS) or equivalent authentication for all service-to-service API communications within the platform."},
        ],
    },
    {
        "domain_id": "10",
        "domain_name": "Password Management",
        "controls": [
            {"ref": "10.a", "name": "Password Policy Standards", "objective": "Enforce password complexity requirements including minimum length of 12 characters, complexity rules, and prohibition of commonly used passwords."},
            {"ref": "10.b", "name": "Multi-Factor Authentication", "objective": "Require multi-factor authentication (MFA) for all user accounts, administrative access, and remote connections."},
            {"ref": "10.c", "name": "Credential Storage Security", "objective": "Store all credentials using strong, salted cryptographic hashing algorithms (bcrypt, Argon2) and never in plaintext."},
            {"ref": "10.d", "name": "Service Account and Secret Management", "objective": "Manage service account credentials and secrets through a centralized vault with rotation policies and audit logging."},
        ],
    },
    {
        "domain_id": "11",
        "domain_name": "Access Control",
        "controls": [
            {"ref": "11.a", "name": "Role-Based Access Control", "objective": "Implement role-based access control (RBAC) with principle of least privilege enforced across all systems and data repositories."},
            {"ref": "11.b", "name": "User Access Provisioning and Deprovisioning", "objective": "Automate user lifecycle management including access provisioning, periodic reviews, and timely deprovisioning upon role change or termination."},
            {"ref": "11.c", "name": "Privileged Access Management", "objective": "Implement privileged access management (PAM) controls including just-in-time access, session recording, and privileged session monitoring."},
            {"ref": "11.d", "name": "Access Review and Recertification", "objective": "Conduct quarterly access reviews and recertification for all users with access to sensitive systems and PHI data."},
        ],
    },
    {
        "domain_id": "12",
        "domain_name": "Audit Logging & Monitoring",
        "controls": [
            {"ref": "12.a", "name": "Centralized Audit Log Collection", "objective": "Aggregate all security-relevant audit logs into a centralized SIEM platform with real-time ingestion and correlation."},
            {"ref": "12.b", "name": "Audit Log Integrity Protection", "objective": "Protect audit logs from tampering using immutable storage, cryptographic hashing, and write-once retention policies."},
            {"ref": "12.c", "name": "Security Event Monitoring and Alerting", "objective": "Implement 24/7 security monitoring with automated alerting for critical events, anomalous behavior, and policy violations."},
            {"ref": "12.d", "name": "Audit Log Retention", "objective": "Retain audit logs for a minimum of 7 years for HIPAA compliance with tiered storage and searchable archives."},
            {"ref": "12.e", "name": "PHI Access Audit Trail", "objective": "Maintain a detailed audit trail of all access to protected health information including user identity, timestamp, action, and data accessed."},
        ],
    },
    {
        "domain_id": "13",
        "domain_name": "Education, Training & Awareness",
        "controls": [
            {"ref": "13.a", "name": "Security Awareness Training Program", "objective": "Provide annual security awareness training to all employees covering phishing, social engineering, data handling, and incident reporting."},
            {"ref": "13.b", "name": "Role-Based Security Training", "objective": "Deliver role-specific security training for developers, administrators, and data handlers addressing their unique security responsibilities."},
            {"ref": "13.c", "name": "Phishing Simulation and Testing", "objective": "Conduct regular phishing simulation campaigns to assess employee awareness and identify training gaps with measurable metrics."},
        ],
    },
    {
        "domain_id": "14",
        "domain_name": "Third Party Assurance",
        "controls": [
            {"ref": "14.a", "name": "Vendor Risk Assessment Program", "objective": "Conduct risk assessments of all third-party vendors accessing sensitive data or systems before engagement and annually thereafter."},
            {"ref": "14.b", "name": "Third-Party Security Requirements", "objective": "Define and enforce security requirements in all vendor contracts including data protection, breach notification, and audit rights."},
            {"ref": "14.c", "name": "Supply Chain Security Monitoring", "objective": "Continuously monitor third-party vendor security posture and software supply chain integrity with automated risk scoring."},
        ],
    },
    {
        "domain_id": "15",
        "domain_name": "Incident Management",
        "controls": [
            {"ref": "15.a", "name": "Incident Response Plan", "objective": "Maintain a documented incident response plan with defined roles, communication procedures, and escalation paths tested annually."},
            {"ref": "15.b", "name": "Incident Detection and Classification", "objective": "Implement automated incident detection with a classification framework that categorizes incidents by severity, type, and data impact."},
            {"ref": "15.c", "name": "Incident Containment and Eradication", "objective": "Establish procedures for rapid incident containment and eradication including automated isolation capabilities and forensic preservation."},
            {"ref": "15.d", "name": "Post-Incident Review and Lessons Learned", "objective": "Conduct post-incident reviews within 5 business days of resolution with documented lessons learned and remediation tracking."},
        ],
    },
    {
        "domain_id": "16",
        "domain_name": "Business Continuity & Disaster Recovery",
        "controls": [
            {"ref": "16.a", "name": "Business Continuity Plan", "objective": "Maintain a business continuity plan addressing critical system recovery priorities, RTO/RPO targets, and resource requirements."},
            {"ref": "16.b", "name": "Disaster Recovery Testing", "objective": "Conduct disaster recovery tests at least annually including full failover exercises with documented results and remediation of gaps."},
            {"ref": "16.c", "name": "Backup and Restoration Procedures", "objective": "Implement automated backup procedures with encryption, offsite storage, and regular restoration testing to verify data integrity."},
            {"ref": "16.d", "name": "Resilient Architecture Design", "objective": "Design system architecture for high availability with multi-region failover, auto-scaling, and self-healing infrastructure capabilities."},
        ],
    },
    {
        "domain_id": "17",
        "domain_name": "Risk Management",
        "controls": [
            {"ref": "17.a", "name": "Risk Assessment Program", "objective": "Conduct comprehensive risk assessments annually and upon significant changes, identifying threats, vulnerabilities, and impacts to information assets."},
            {"ref": "17.b", "name": "Risk Treatment and Mitigation", "objective": "Develop and track risk treatment plans with clear ownership, timelines, and acceptance criteria approved by senior management."},
            {"ref": "17.c", "name": "Risk Register and Tracking", "objective": "Maintain a centralized risk register documenting all identified risks, treatments, residual risk levels, and review dates."},
            {"ref": "17.d", "name": "Risk Appetite and Tolerance Framework", "objective": "Define organizational risk appetite and tolerance levels with Board-level approval and communicate to all risk owners."},
        ],
    },
    {
        "domain_id": "18",
        "domain_name": "Physical & Environmental Security",
        "controls": [
            {"ref": "18.a", "name": "Physical Access Controls", "objective": "Implement physical access controls for facilities housing information systems including badge access, visitor logs, and surveillance."},
            {"ref": "18.b", "name": "Data Center Environmental Controls", "objective": "Maintain environmental controls in data center facilities including temperature, humidity, fire suppression, and power redundancy."},
            {"ref": "18.c", "name": "Equipment Security and Disposal", "objective": "Implement equipment security controls including asset tracking, secure disposal, and media sanitization per NIST guidelines."},
        ],
    },
    {
        "domain_id": "19",
        "domain_name": "Data Protection & Privacy",
        "controls": [
            {"ref": "19.a", "name": "Data Classification and Handling", "objective": "Implement a data classification scheme with handling procedures for each classification level including PHI, PII, and confidential data."},
            {"ref": "19.b", "name": "Data Loss Prevention", "objective": "Deploy data loss prevention (DLP) controls to detect and prevent unauthorized transmission of sensitive data across all channels."},
            {"ref": "19.c", "name": "Data Encryption at Rest", "objective": "Encrypt all sensitive data at rest using AES-256 encryption with customer-managed keys and secure key management procedures."},
            {"ref": "19.d", "name": "Privacy Impact Assessments", "objective": "Conduct privacy impact assessments for all new systems and data processing activities involving personal or protected health information."},
            {"ref": "19.e", "name": "Data Subject Rights Management", "objective": "Implement processes to fulfill data subject rights requests including access, correction, deletion, and portability within regulatory timelines."},
        ],
    },
]


# ── Remediation Action Recommendations ────────────────────────────────

_REMEDIATION_ACTIONS: dict[str, list[str]] = {
    "01": [
        "Draft and publish an information security policy document",
        "Assign an information security officer with defined responsibilities",
        "Schedule quarterly policy review cycles with stakeholder sign-off",
    ],
    "02": [
        "Deploy EDR solution (e.g., CrowdStrike Falcon) on all endpoints",
        "Implement application whitelisting on production endpoints",
        "Establish 24-hour SLA for critical endpoint patch deployment",
    ],
    "03": [
        "Implement DLP rules blocking unauthorized removable media",
        "Enable BitLocker or FileVault encryption on all portable media",
        "Establish media sanitization procedures with NIST SP 800-88 compliance",
    ],
    "04": [
        "Enroll all mobile devices in MDM platform (e.g., Intune/Jamf)",
        "Enforce full-device encryption and remote wipe capability",
        "Restrict application sideloading and enforce app store policies",
    ],
    "05": [
        "Upgrade all wireless access points to WPA3 Enterprise",
        "Deploy wireless IDS/IPS for rogue AP detection",
        "Segment guest and corporate wireless networks with VLAN isolation",
    ],
    "06": [
        "Document and enforce CIS Benchmark baseline configurations",
        "Implement automated configuration drift detection with alerts",
        "Integrate security scanning into IaC CI/CD pipelines",
    ],
    "07": [
        "Establish automated monthly vulnerability scanning program",
        "Define and enforce SLA-based remediation timelines by severity",
        "Schedule annual penetration tests with qualified third-party assessors",
    ],
    "08": [
        "Implement micro-segmentation for sensitive data environments",
        "Deploy next-generation firewalls with application-layer inspection",
        "Enable DDoS protection for all internet-facing services",
    ],
    "09": [
        "Enforce TLS 1.3 for all external communications",
        "Implement mTLS for all internal service-to-service traffic",
        "Deploy automated certificate management with renewal alerts",
    ],
    "10": [
        "Enforce 12+ character passwords with complexity requirements",
        "Require MFA for all user and administrative accounts",
        "Deploy HashiCorp Vault for centralized secret management",
    ],
    "11": [
        "Implement RBAC with principle of least privilege across all systems",
        "Automate user provisioning/deprovisioning with identity provider integration",
        "Conduct quarterly access reviews with manager recertification",
    ],
    "12": [
        "Deploy centralized SIEM with real-time log aggregation and correlation",
        "Implement immutable audit log storage with cryptographic integrity",
        "Establish 24/7 SOC monitoring with automated alerting",
    ],
    "13": [
        "Launch annual security awareness training program for all employees",
        "Implement monthly phishing simulation campaigns with metrics tracking",
        "Develop role-specific training for developers and administrators",
    ],
    "14": [
        "Establish vendor risk assessment questionnaire and scoring framework",
        "Require SOC 2 Type II or HITRUST certification from critical vendors",
        "Implement continuous vendor security posture monitoring",
    ],
    "15": [
        "Document and distribute incident response plan with contact trees",
        "Conduct tabletop incident response exercises quarterly",
        "Implement automated incident detection and classification workflows",
    ],
    "16": [
        "Define RTO/RPO targets for all critical systems",
        "Conduct annual disaster recovery failover tests with documentation",
        "Implement multi-region architecture with automated failover",
    ],
    "17": [
        "Conduct annual comprehensive risk assessment with threat modeling",
        "Maintain centralized risk register with executive dashboard",
        "Define and communicate organizational risk appetite framework",
    ],
    "18": [
        "Implement badge-based access control with visitor management",
        "Verify data center environmental controls (temperature, fire suppression)",
        "Establish equipment disposal procedures with chain-of-custody tracking",
    ],
    "19": [
        "Implement data classification scheme with automated tagging",
        "Deploy DLP controls across email, cloud storage, and endpoints",
        "Encrypt all PHI/PII at rest with customer-managed AES-256 keys",
        "Conduct privacy impact assessments for all new data processing",
    ],
}

# ── Effort estimates per domain (hours) ───────────────────────────────

_EFFORT_ESTIMATES: dict[str, int] = {
    "01": 40, "02": 80, "03": 24, "04": 40, "05": 32,
    "06": 60, "07": 80, "08": 100, "09": 40, "10": 40,
    "11": 80, "12": 100, "13": 40, "14": 60, "15": 80,
    "16": 100, "17": 60, "18": 40, "19": 100,
}


class HITRUSTService:
    """Manages HITRUST CSF compliance operations."""

    def __init__(self, settings: HITRUSTSettings) -> None:
        self.settings = settings

    # ── Assessment Management ─────────────────────────────────────────

    async def create_assessment(
        self,
        org_id: uuid.UUID,
        body: AssessmentCreate,
        db: AsyncSession,
    ) -> AssessmentResponse:
        """Create a HITRUST CSF assessment with all 19 domains pre-populated."""
        # Check for existing active assessment
        existing_result = await db.execute(
            select(HITRUSTAssessment).where(
                HITRUSTAssessment.org_id == org_id,
                HITRUSTAssessment.status.in_(["draft", "in_progress", "under_review", "submitted"]),
            )
        )
        existing = existing_result.scalar_one_or_none()

        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An active HITRUST assessment already exists for this organization. "
                       "Complete or archive the current assessment before creating a new one.",
            )

        assessment = HITRUSTAssessment(
            org_id=org_id,
            assessment_type=body.assessment_type.value,
            status="draft",
            csf_version=self.settings.csf_version,
            assessor_org=body.assessor_org or self.settings.hitrust_assessor_org,
            assessor_contact_email=body.assessor_contact_email,
            scope_description=body.scope_description,
            facility_count=body.facility_count,
            target_certification_date=body.target_certification_date,
        )
        db.add(assessment)
        await db.flush()

        # Pre-populate all 19 CSF domains with their controls
        total_controls = 0
        for domain in HITRUST_CSF_DOMAINS:
            for control in domain["controls"]:
                mapping = HITRUSTControlMapping(
                    assessment_id=assessment.id,
                    org_id=org_id,
                    domain_id=domain["domain_id"],
                    domain_name=domain["domain_name"],
                    control_ref=control["ref"],
                    control_name=control["name"],
                    control_objective=control["objective"],
                    implementation_group=1,
                    status="not_assessed",
                )
                db.add(mapping)
                total_controls += 1

                if total_controls >= self.settings.max_control_mappings_per_assessment:
                    break
            if total_controls >= self.settings.max_control_mappings_per_assessment:
                break

        await db.flush()

        logger.info(
            "hitrust_assessment_created",
            org_id=str(org_id),
            assessment_id=str(assessment.id),
            assessment_type=body.assessment_type.value,
            csf_version=self.settings.csf_version,
            total_controls=total_controls,
        )

        return AssessmentResponse(
            id=assessment.id,
            org_id=org_id,
            assessment_type=assessment.assessment_type,
            status=assessment.status,
            csf_version=assessment.csf_version,
            assessor_org=assessment.assessor_org,
            assessor_contact_email=assessment.assessor_contact_email,
            scope_description=assessment.scope_description,
            facility_count=assessment.facility_count,
            target_certification_date=assessment.target_certification_date,
            certification_date=assessment.certification_date,
            expiry_date=assessment.expiry_date,
            total_controls=total_controls,
            assessed_controls=0,
            compliant_controls=0,
            created_at=assessment.created_at,
            updated_at=assessment.updated_at,
        )

    async def get_assessment(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
    ) -> AssessmentResponse:
        """Get the current active assessment for the organization."""
        result = await db.execute(
            select(HITRUSTAssessment)
            .where(HITRUSTAssessment.org_id == org_id)
            .order_by(HITRUSTAssessment.created_at.desc())
            .limit(1)
        )
        assessment = result.scalar_one_or_none()

        if assessment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No HITRUST assessment found for this organization.",
            )

        # Get control counts
        total_result = await db.execute(
            select(func.count()).where(
                HITRUSTControlMapping.assessment_id == assessment.id,
            )
        )
        total_controls = total_result.scalar_one()

        assessed_result = await db.execute(
            select(func.count()).where(
                HITRUSTControlMapping.assessment_id == assessment.id,
                HITRUSTControlMapping.status != "not_assessed",
            )
        )
        assessed_controls = assessed_result.scalar_one()

        compliant_result = await db.execute(
            select(func.count()).where(
                HITRUSTControlMapping.assessment_id == assessment.id,
                HITRUSTControlMapping.status == "compliant",
            )
        )
        compliant_controls = compliant_result.scalar_one()

        return AssessmentResponse(
            id=assessment.id,
            org_id=org_id,
            assessment_type=assessment.assessment_type,
            status=assessment.status,
            csf_version=assessment.csf_version,
            assessor_org=assessment.assessor_org,
            assessor_contact_email=assessment.assessor_contact_email,
            scope_description=assessment.scope_description,
            facility_count=assessment.facility_count,
            target_certification_date=assessment.target_certification_date,
            certification_date=assessment.certification_date,
            expiry_date=assessment.expiry_date,
            total_controls=total_controls,
            assessed_controls=assessed_controls,
            compliant_controls=compliant_controls,
            created_at=assessment.created_at,
            updated_at=assessment.updated_at,
        )

    async def update_assessment(
        self,
        org_id: uuid.UUID,
        body: AssessmentUpdate,
        db: AsyncSession,
    ) -> AssessmentResponse:
        """Update the current assessment."""
        result = await db.execute(
            select(HITRUSTAssessment)
            .where(HITRUSTAssessment.org_id == org_id)
            .order_by(HITRUSTAssessment.created_at.desc())
            .limit(1)
        )
        assessment = result.scalar_one_or_none()

        if assessment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No HITRUST assessment found for this organization.",
            )

        update_values: dict[str, Any] = {}
        if body.status is not None:
            update_values["status"] = body.status.value
            # Set certification dates on status transitions
            if body.status.value == "certified":
                now = datetime.now(UTC)
                update_values["certification_date"] = now
                # R2 assessments are valid for 2 years, others for 1 year
                validity_years = 2 if assessment.assessment_type == "r2" else 1
                update_values["expiry_date"] = now + timedelta(days=365 * validity_years)
        if body.assessor_org is not None:
            update_values["assessor_org"] = body.assessor_org
        if body.assessor_contact_email is not None:
            update_values["assessor_contact_email"] = body.assessor_contact_email
        if body.target_certification_date is not None:
            update_values["target_certification_date"] = body.target_certification_date
        if body.scope_description is not None:
            update_values["scope_description"] = body.scope_description
        if body.facility_count is not None:
            update_values["facility_count"] = body.facility_count

        if update_values:
            await db.execute(
                update(HITRUSTAssessment)
                .where(HITRUSTAssessment.id == assessment.id)
                .values(**update_values)
            )
            await db.flush()

        logger.info(
            "hitrust_assessment_updated",
            org_id=str(org_id),
            assessment_id=str(assessment.id),
            updated_fields=list(update_values.keys()),
        )

        return await self.get_assessment(org_id, db)

    # ── Control Mapping Management ────────────────────────────────────

    async def list_control_mappings(
        self,
        org_id: uuid.UUID,
        assessment_id: uuid.UUID,
        db: AsyncSession,
        category: str | None = None,
        control_status: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> ControlMappingListResponse:
        """List control mappings with optional filtering."""
        page_size = min(page_size, 100)
        offset = (page - 1) * page_size

        query = select(HITRUSTControlMapping).where(
            HITRUSTControlMapping.assessment_id == assessment_id,
            HITRUSTControlMapping.org_id == org_id,
        )

        if category:
            query = query.where(HITRUSTControlMapping.domain_id == category)
        if control_status:
            query = query.where(HITRUSTControlMapping.status == control_status)

        # Count
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await db.execute(count_query)
        total = count_result.scalar_one()

        # Fetch
        query = query.order_by(
            HITRUSTControlMapping.domain_id,
            HITRUSTControlMapping.control_ref,
        ).offset(offset).limit(page_size)
        result = await db.execute(query)
        mappings = result.scalars().all()

        items = [
            ControlMappingResponse(
                id=m.id,
                assessment_id=m.assessment_id,
                org_id=m.org_id,
                domain_id=m.domain_id,
                domain_name=m.domain_name,
                control_ref=m.control_ref,
                control_name=m.control_name,
                control_objective=m.control_objective,
                implementation_group=m.implementation_group,
                status=m.status,
                maturity_level=m.maturity_level,
                implementation_notes=m.implementation_notes,
                evidence_description=m.evidence_description,
                evidence_artifacts=m.evidence_artifacts,
                remediation_deadline=m.remediation_deadline,
                assigned_to=m.assigned_to,
                risk_score=m.risk_score,
                created_at=m.created_at,
                updated_at=m.updated_at,
            )
            for m in mappings
        ]

        return ControlMappingListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )

    async def update_control_mapping(
        self,
        org_id: uuid.UUID,
        mapping_id: uuid.UUID,
        body: ControlMappingUpdate,
        db: AsyncSession,
    ) -> ControlMappingResponse:
        """Update an individual control mapping."""
        result = await db.execute(
            select(HITRUSTControlMapping).where(
                HITRUSTControlMapping.id == mapping_id,
                HITRUSTControlMapping.org_id == org_id,
            )
        )
        mapping = result.scalar_one_or_none()

        if mapping is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Control mapping {mapping_id} not found for this organization.",
            )

        update_values: dict[str, Any] = {}
        if body.status is not None:
            update_values["status"] = body.status.value
        if body.maturity_level is not None:
            update_values["maturity_level"] = body.maturity_level.value
        if body.implementation_notes is not None:
            update_values["implementation_notes"] = body.implementation_notes
        if body.evidence_description is not None:
            update_values["evidence_description"] = body.evidence_description
        if body.remediation_deadline is not None:
            update_values["remediation_deadline"] = body.remediation_deadline
        if body.assigned_to is not None:
            update_values["assigned_to"] = body.assigned_to
        if body.risk_score is not None:
            update_values["risk_score"] = body.risk_score

        if update_values:
            await db.execute(
                update(HITRUSTControlMapping)
                .where(HITRUSTControlMapping.id == mapping_id)
                .values(**update_values)
            )
            await db.flush()

        # Re-fetch the updated mapping
        result = await db.execute(
            select(HITRUSTControlMapping).where(
                HITRUSTControlMapping.id == mapping_id,
            )
        )
        mapping = result.scalar_one()

        logger.info(
            "hitrust_control_updated",
            org_id=str(org_id),
            mapping_id=str(mapping_id),
            control_ref=mapping.control_ref,
            updated_fields=list(update_values.keys()),
        )

        return ControlMappingResponse(
            id=mapping.id,
            assessment_id=mapping.assessment_id,
            org_id=mapping.org_id,
            domain_id=mapping.domain_id,
            domain_name=mapping.domain_name,
            control_ref=mapping.control_ref,
            control_name=mapping.control_name,
            control_objective=mapping.control_objective,
            implementation_group=mapping.implementation_group,
            status=mapping.status,
            maturity_level=mapping.maturity_level,
            implementation_notes=mapping.implementation_notes,
            evidence_description=mapping.evidence_description,
            evidence_artifacts=mapping.evidence_artifacts,
            remediation_deadline=mapping.remediation_deadline,
            assigned_to=mapping.assigned_to,
            risk_score=mapping.risk_score,
            created_at=mapping.created_at,
            updated_at=mapping.updated_at,
        )

    # ── Compliance Dashboard ──────────────────────────────────────────

    async def get_compliance_dashboard(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
    ) -> ComplianceDashboard:
        """Aggregate compliance stats into a dashboard."""
        now = datetime.now(UTC)

        # Get latest assessment
        assessment_result = await db.execute(
            select(HITRUSTAssessment)
            .where(HITRUSTAssessment.org_id == org_id)
            .order_by(HITRUSTAssessment.created_at.desc())
            .limit(1)
        )
        assessment = assessment_result.scalar_one_or_none()

        if assessment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No HITRUST assessment found. Create one first via POST /api/v1/hitrust/assessments.",
            )

        # Get all control mappings for this assessment
        mappings_result = await db.execute(
            select(HITRUSTControlMapping).where(
                HITRUSTControlMapping.assessment_id == assessment.id,
            )
        )
        mappings = mappings_result.scalars().all()

        # Controls by status
        status_counts: dict[str, int] = {
            "not_assessed": 0,
            "in_progress": 0,
            "compliant": 0,
            "non_compliant": 0,
            "partially_compliant": 0,
            "not_applicable": 0,
        }
        for m in mappings:
            if m.status in status_counts:
                status_counts[m.status] += 1

        controls_by_status = ControlsByStatus(**status_counts)

        # Maturity distribution
        maturity_counts: dict[str, int] = {
            "level_1_policy": 0,
            "level_2_procedure": 0,
            "level_3_implemented": 0,
            "level_4_measured": 0,
            "level_5_managed": 0,
            "unassessed": 0,
        }
        maturity_key_map = {
            "1_policy": "level_1_policy",
            "2_procedure": "level_2_procedure",
            "3_implemented": "level_3_implemented",
            "4_measured": "level_4_measured",
            "5_managed": "level_5_managed",
        }
        for m in mappings:
            if m.maturity_level and m.maturity_level in maturity_key_map:
                maturity_counts[maturity_key_map[m.maturity_level]] += 1
            else:
                maturity_counts["unassessed"] += 1

        maturity_distribution = MaturityDistribution(**maturity_counts)

        # Overall score: weighted by maturity level
        total_controls = len(mappings)
        applicable_controls = [m for m in mappings if m.status != "not_applicable"]
        assessed_controls = [m for m in mappings if m.status != "not_assessed"]

        if applicable_controls:
            maturity_weights = {
                "1_policy": 20.0,
                "2_procedure": 40.0,
                "3_implemented": 60.0,
                "4_measured": 80.0,
                "5_managed": 100.0,
            }
            total_score = 0.0
            scored_count = 0
            for m in applicable_controls:
                if m.status == "compliant" and m.maturity_level in maturity_weights:
                    total_score += maturity_weights[m.maturity_level]
                    scored_count += 1
                elif m.status == "partially_compliant" and m.maturity_level in maturity_weights:
                    total_score += maturity_weights[m.maturity_level] * 0.5
                    scored_count += 1
                elif m.status == "compliant":
                    # Compliant without maturity defaults to level 3
                    total_score += 60.0
                    scored_count += 1
                else:
                    scored_count += 1

            overall_score = round(total_score / scored_count, 2) if scored_count > 0 else 0.0
        else:
            overall_score = 0.0

        # Gaps
        gaps_count = status_counts["non_compliant"] + status_counts["partially_compliant"]
        critical_gaps = sum(
            1 for m in mappings
            if m.risk_score is not None and m.risk_score >= 80.0
            and m.status in ("non_compliant", "partially_compliant")
        )

        # Domain summaries
        domain_data: dict[str, dict[str, Any]] = {}
        for m in mappings:
            if m.domain_id not in domain_data:
                domain_data[m.domain_id] = {
                    "domain_name": m.domain_name,
                    "total": 0,
                    "compliant": 0,
                    "non_compliant": 0,
                }
            domain_data[m.domain_id]["total"] += 1
            if m.status == "compliant":
                domain_data[m.domain_id]["compliant"] += 1
            elif m.status in ("non_compliant", "partially_compliant"):
                domain_data[m.domain_id]["non_compliant"] += 1

        domains_summary = [
            DomainSummary(
                domain_id=did,
                domain_name=dinfo["domain_name"],
                total_controls=dinfo["total"],
                compliant_controls=dinfo["compliant"],
                non_compliant_controls=dinfo["non_compliant"],
                compliance_percentage=round(
                    (dinfo["compliant"] / dinfo["total"] * 100) if dinfo["total"] > 0 else 0.0,
                    2,
                ),
            )
            for did, dinfo in sorted(domain_data.items())
        ]

        return ComplianceDashboard(
            org_id=org_id,
            assessment_id=assessment.id,
            assessment_type=assessment.assessment_type,
            csf_version=assessment.csf_version,
            overall_score=overall_score,
            controls_by_status=controls_by_status,
            maturity_distribution=maturity_distribution,
            gaps_count=gaps_count,
            critical_gaps=critical_gaps,
            total_controls=total_controls,
            assessed_controls=len(assessed_controls),
            domains_summary=domains_summary,
            last_updated_at=now,
        )

    # ── Remediation Plan ──────────────────────────────────────────────

    async def get_remediation_plan(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
    ) -> RemediationPlanResponse:
        """Generate a remediation plan for all non-compliant controls."""
        now = datetime.now(UTC)

        # Get latest assessment
        assessment_result = await db.execute(
            select(HITRUSTAssessment)
            .where(HITRUSTAssessment.org_id == org_id)
            .order_by(HITRUSTAssessment.created_at.desc())
            .limit(1)
        )
        assessment = assessment_result.scalar_one_or_none()

        if assessment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No HITRUST assessment found.",
            )

        # Get non-compliant and partially-compliant controls
        gap_result = await db.execute(
            select(HITRUSTControlMapping).where(
                HITRUSTControlMapping.assessment_id == assessment.id,
                HITRUSTControlMapping.status.in_(["non_compliant", "partially_compliant", "not_assessed"]),
            ).order_by(
                HITRUSTControlMapping.risk_score.desc().nullslast(),
                HITRUSTControlMapping.domain_id,
                HITRUSTControlMapping.control_ref,
            )
        )
        gap_mappings = gap_result.scalars().all()

        entries: list[RemediationPlanEntry] = []
        critical_count = 0
        high_count = 0
        medium_count = 0
        low_count = 0
        total_hours = 0

        for m in gap_mappings:
            # Determine gap severity based on risk score and status
            if m.risk_score is not None and m.risk_score >= 80.0:
                severity = GapSeverity.CRITICAL.value
                critical_count += 1
            elif m.risk_score is not None and m.risk_score >= 60.0:
                severity = GapSeverity.HIGH.value
                high_count += 1
            elif m.risk_score is not None and m.risk_score >= 40.0:
                severity = GapSeverity.MEDIUM.value
                medium_count += 1
            elif m.status == "non_compliant":
                severity = GapSeverity.HIGH.value
                high_count += 1
            elif m.status == "not_assessed":
                severity = GapSeverity.MEDIUM.value
                medium_count += 1
            else:
                severity = GapSeverity.LOW.value
                low_count += 1

            # Target maturity: at minimum level 3 (implemented)
            target_maturity = MaturityLevel.LEVEL_3_IMPLEMENTED.value
            if m.maturity_level in ("3_implemented", "4_measured"):
                target_maturity = MaturityLevel.LEVEL_5_MANAGED.value

            # Recommended actions from domain-specific map
            recommended_actions = _REMEDIATION_ACTIONS.get(m.domain_id, [
                "Assess current control implementation status",
                "Document gaps and create remediation timeline",
                "Implement required controls and collect evidence",
            ])

            estimated_effort = _EFFORT_ESTIMATES.get(m.domain_id, 40)
            total_hours += estimated_effort

            days_until_deadline = None
            if m.remediation_deadline:
                delta = m.remediation_deadline - now
                days_until_deadline = max(0, delta.days)

            entries.append(RemediationPlanEntry(
                control_mapping_id=m.id,
                domain_id=m.domain_id,
                domain_name=m.domain_name,
                control_ref=m.control_ref,
                control_name=m.control_name,
                current_status=m.status,
                current_maturity=m.maturity_level,
                target_maturity=target_maturity,
                gap_severity=severity,
                risk_score=m.risk_score,
                remediation_deadline=m.remediation_deadline,
                assigned_to=m.assigned_to,
                recommended_actions=recommended_actions,
                estimated_effort_hours=estimated_effort,
                days_until_deadline=days_until_deadline,
            ))

        return RemediationPlanResponse(
            org_id=org_id,
            assessment_id=assessment.id,
            total_items=len(entries),
            critical_items=critical_count,
            high_items=high_count,
            medium_items=medium_count,
            low_items=low_count,
            total_estimated_hours=total_hours,
            entries=entries,
            generated_at=now,
        )

    # ── Compliance Report ─────────────────────────────────────────────

    async def generate_compliance_report(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
    ) -> HITRUSTComplianceReport:
        """Generate a full HITRUST CSF compliance report."""
        now = datetime.now(UTC)

        # Get dashboard data for metrics
        dashboard = await self.get_compliance_dashboard(org_id, db)

        # Get latest assessment
        assessment_result = await db.execute(
            select(HITRUSTAssessment)
            .where(HITRUSTAssessment.org_id == org_id)
            .order_by(HITRUSTAssessment.created_at.desc())
            .limit(1)
        )
        assessment = assessment_result.scalar_one_or_none()

        if assessment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No HITRUST assessment found.",
            )

        # Determine overall status
        if dashboard.overall_score >= 80.0:
            overall_status = "Substantially Compliant"
        elif dashboard.overall_score >= 60.0:
            overall_status = "Partially Compliant"
        elif dashboard.overall_score >= 40.0:
            overall_status = "Below Expectations"
        else:
            overall_status = "Non-Compliant"

        # Build report sections
        sections: list[ReportSection] = []

        # Executive summary section
        sections.append(ReportSection(
            section_title="Executive Summary",
            section_content=(
                f"This report presents the findings of the HITRUST CSF v{dashboard.csf_version} "
                f"assessment for the Deep Genome Research platform. The assessment covered "
                f"{dashboard.total_controls} controls across 19 CSF domains. "
                f"The overall compliance score is {dashboard.overall_score}% "
                f"({overall_status}). "
                f"{dashboard.controls_by_status.compliant} controls are fully compliant, "
                f"{dashboard.controls_by_status.non_compliant} are non-compliant, and "
                f"{dashboard.controls_by_status.partially_compliant} are partially compliant. "
                f"There are {dashboard.critical_gaps} critical gaps requiring immediate attention."
            ),
            controls_referenced=[],
        ))

        # Scope section
        sections.append(ReportSection(
            section_title="Assessment Scope",
            section_content=(
                f"Assessment Type: {assessment.assessment_type.upper()}\n"
                f"CSF Version: {assessment.csf_version}\n"
                f"Assessor Organization: {assessment.assessor_org or 'Internal'}\n"
                f"Facilities in Scope: {assessment.facility_count}\n"
                f"Scope Description: {assessment.scope_description}\n"
                f"Assessment Status: {assessment.status}"
            ),
            controls_referenced=[],
        ))

        # Methodology section
        methodology = (
            f"This assessment was conducted in accordance with the HITRUST CSF v{dashboard.csf_version} "
            "methodology. Controls were evaluated against a 5-level maturity model: "
            "Policy (Level 1), Procedure (Level 2), Implemented (Level 3), "
            "Measured (Level 4), and Managed (Level 5). Each control was assessed for "
            "implementation effectiveness and supporting evidence was collected and reviewed. "
            "Scoring follows the HITRUST PRISMA methodology where each maturity level "
            "contributes proportionally to the overall compliance score."
        )
        sections.append(ReportSection(
            section_title="Assessment Methodology",
            section_content=methodology,
            controls_referenced=[],
        ))

        # Domain-by-domain sections
        all_mappings_result = await db.execute(
            select(HITRUSTControlMapping).where(
                HITRUSTControlMapping.assessment_id == assessment.id,
            ).order_by(
                HITRUSTControlMapping.domain_id,
                HITRUSTControlMapping.control_ref,
            )
        )
        all_mappings = all_mappings_result.scalars().all()

        domain_groups: dict[str, list[HITRUSTControlMapping]] = {}
        for m in all_mappings:
            domain_groups.setdefault(m.domain_id, []).append(m)

        for domain_id in sorted(domain_groups.keys()):
            controls = domain_groups[domain_id]
            domain_name = controls[0].domain_name
            compliant = sum(1 for c in controls if c.status == "compliant")
            non_compliant = sum(1 for c in controls if c.status in ("non_compliant", "partially_compliant"))
            total = len(controls)
            pct = round((compliant / total * 100) if total > 0 else 0, 1)

            control_details = []
            for c in controls:
                maturity_str = c.maturity_level or "Not assessed"
                control_details.append(
                    f"  - {c.control_ref} ({c.control_name}): Status={c.status}, Maturity={maturity_str}"
                )

            sections.append(ReportSection(
                section_title=f"Domain {domain_id}: {domain_name}",
                section_content=(
                    f"Compliance: {compliant}/{total} controls ({pct}%)\n"
                    f"Non-compliant/Partial: {non_compliant}\n\n"
                    "Control Details:\n" + "\n".join(control_details)
                ),
                controls_referenced=[c.control_ref for c in controls],
            ))

        # Maturity distribution section
        sections.append(ReportSection(
            section_title="Maturity Distribution Analysis",
            section_content=(
                f"Level 1 (Policy): {dashboard.maturity_distribution.level_1_policy} controls\n"
                f"Level 2 (Procedure): {dashboard.maturity_distribution.level_2_procedure} controls\n"
                f"Level 3 (Implemented): {dashboard.maturity_distribution.level_3_implemented} controls\n"
                f"Level 4 (Measured): {dashboard.maturity_distribution.level_4_measured} controls\n"
                f"Level 5 (Managed): {dashboard.maturity_distribution.level_5_managed} controls\n"
                f"Unassessed: {dashboard.maturity_distribution.unassessed} controls"
            ),
            controls_referenced=[],
        ))

        # Critical findings
        critical_findings: list[str] = []
        non_compliant_mappings = [m for m in all_mappings if m.status == "non_compliant"]
        for m in non_compliant_mappings[:10]:  # Top 10 critical findings
            risk_info = f" (Risk Score: {m.risk_score})" if m.risk_score else ""
            critical_findings.append(
                f"[{m.control_ref}] {m.control_name} - Domain: {m.domain_name}{risk_info}"
            )

        if dashboard.critical_gaps > 0:
            critical_findings.insert(0, f"{dashboard.critical_gaps} controls have critical risk scores (>=80).")

        # Recommendations
        recommendations = [
            "Prioritize remediation of critical and high-severity gaps identified in this assessment.",
            "Implement automated evidence collection for continuous compliance monitoring.",
            "Establish a recurring assessment cadence aligned with HITRUST certification renewal timelines.",
        ]

        if dashboard.controls_by_status.not_assessed > 0:
            recommendations.append(
                f"Complete assessment of {dashboard.controls_by_status.not_assessed} "
                "controls that remain unassessed."
            )

        if dashboard.maturity_distribution.unassessed > 10:
            recommendations.append(
                "Assign maturity levels to all assessed controls to improve scoring accuracy."
            )

        if dashboard.overall_score < 60.0:
            recommendations.append(
                "Consider engaging an external HITRUST assessor to identify quick wins "
                "and develop a targeted remediation roadmap."
            )

        if dashboard.controls_by_status.non_compliant > 5:
            recommendations.append(
                "Conduct a risk-based prioritization workshop to address non-compliant controls "
                "with the highest business impact."
            )

        logger.info(
            "hitrust_compliance_report_generated",
            org_id=str(org_id),
            assessment_id=str(assessment.id),
            overall_score=dashboard.overall_score,
            total_controls=dashboard.total_controls,
        )

        return HITRUSTComplianceReport(
            id=uuid.uuid4(),
            org_id=org_id,
            assessment_id=assessment.id,
            report_title=f"HITRUST CSF v{dashboard.csf_version} Compliance Report",
            csf_version=dashboard.csf_version,
            assessment_type=assessment.assessment_type,
            overall_score=dashboard.overall_score,
            overall_status=overall_status,
            executive_summary=sections[0].section_content,
            scope_description=assessment.scope_description,
            methodology=methodology,
            sections=sections,
            domains_summary=dashboard.domains_summary,
            total_controls=dashboard.total_controls,
            compliant_controls=dashboard.controls_by_status.compliant,
            non_compliant_controls=dashboard.controls_by_status.non_compliant,
            partially_compliant_controls=dashboard.controls_by_status.partially_compliant,
            not_assessed_controls=dashboard.controls_by_status.not_assessed,
            critical_findings=critical_findings,
            recommendations=recommendations,
            generated_at=now,
            generated_by="DGR HITRUST Compliance Service",
        )

    # ── Evidence Collection ───────────────────────────────────────────

    async def collect_evidence(
        self,
        org_id: uuid.UUID,
        mapping_id: uuid.UUID,
        body: EvidenceCollectionRequest,
        db: AsyncSession,
    ) -> EvidenceCollectionResponse:
        """Collect evidence for a control mapping."""
        # Verify the control mapping exists and belongs to the org
        mapping_result = await db.execute(
            select(HITRUSTControlMapping).where(
                HITRUSTControlMapping.id == mapping_id,
                HITRUSTControlMapping.org_id == org_id,
            )
        )
        mapping = mapping_result.scalar_one_or_none()

        if mapping is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Control mapping {mapping_id} not found for this organization.",
            )

        # Determine if this is auto-collected
        auto_collected = (
            self.settings.auto_evidence_collection_enabled
            and body.source_system != "manual"
        )

        # Create evidence record
        evidence = HITRUSTEvidenceRecord(
            control_mapping_id=mapping_id,
            org_id=org_id,
            evidence_type=body.evidence_type.value,
            source_system=body.source_system,
            description=body.description,
            collector_email=body.collector_email,
            artifact_url=body.artifact_url,
            collection_status="collected",
            validation_status="pending_review",
            auto_collected=auto_collected,
        )
        db.add(evidence)

        # Update the control mapping's evidence artifacts list
        current_artifacts = mapping.evidence_artifacts or []
        current_artifacts.append({
            "evidence_id": str(evidence.id),
            "type": body.evidence_type.value,
            "source": body.source_system,
            "description": body.description,
            "url": body.artifact_url,
            "collected_at": datetime.now(UTC).isoformat(),
            "auto_collected": auto_collected,
        })

        await db.execute(
            update(HITRUSTControlMapping)
            .where(HITRUSTControlMapping.id == mapping_id)
            .values(
                evidence_artifacts=current_artifacts,
                evidence_description=(
                    body.description
                    if not mapping.evidence_description
                    else f"{mapping.evidence_description}\n{body.description}"
                ),
            )
        )
        await db.flush()

        logger.info(
            "hitrust_evidence_collected",
            org_id=str(org_id),
            mapping_id=str(mapping_id),
            control_ref=mapping.control_ref,
            evidence_type=body.evidence_type.value,
            auto_collected=auto_collected,
        )

        return EvidenceCollectionResponse(
            id=evidence.id,
            control_mapping_id=mapping_id,
            evidence_type=body.evidence_type.value,
            source_system=body.source_system,
            description=body.description,
            collector_email=body.collector_email,
            artifact_url=body.artifact_url,
            collection_status="collected",
            validation_status="pending_review",
            collected_at=evidence.collected_at,
            auto_collected=auto_collected,
        )

    # ── Gap Analysis ──────────────────────────────────────────────────

    async def get_gap_analysis(
        self,
        org_id: uuid.UUID,
        db: AsyncSession,
    ) -> GapAnalysisResponse:
        """Perform a detailed gap analysis with severity ratings."""
        now = datetime.now(UTC)

        # Get latest assessment
        assessment_result = await db.execute(
            select(HITRUSTAssessment)
            .where(HITRUSTAssessment.org_id == org_id)
            .order_by(HITRUSTAssessment.created_at.desc())
            .limit(1)
        )
        assessment = assessment_result.scalar_one_or_none()

        if assessment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No HITRUST assessment found.",
            )

        # Get all non-compliant and partially-compliant controls
        gap_result = await db.execute(
            select(HITRUSTControlMapping).where(
                HITRUSTControlMapping.assessment_id == assessment.id,
                HITRUSTControlMapping.status.in_(["non_compliant", "partially_compliant"]),
            ).order_by(
                HITRUSTControlMapping.risk_score.desc().nullslast(),
                HITRUSTControlMapping.domain_id,
            )
        )
        gap_mappings = gap_result.scalars().all()

        entries: list[GapAnalysisEntry] = []
        critical_count = 0
        high_count = 0
        medium_count = 0
        low_count = 0

        # Regulatory reference mappings for each domain
        regulatory_refs: dict[str, list[str]] = {
            "01": ["NIST CSF ID.GV-1", "ISO 27001 A.5.1", "HIPAA §164.308(a)(1)"],
            "02": ["NIST CSF PR.PT-1", "ISO 27001 A.12.2", "HIPAA §164.308(a)(5)"],
            "03": ["NIST CSF PR.PT-2", "ISO 27001 A.8.3", "HIPAA §164.310(d)(1)"],
            "04": ["NIST CSF PR.AC-3", "ISO 27001 A.6.2", "HIPAA §164.310(d)(1)"],
            "05": ["NIST CSF PR.AC-5", "ISO 27001 A.13.1", "HIPAA §164.312(e)(1)"],
            "06": ["NIST CSF PR.IP-1", "ISO 27001 A.12.5", "HIPAA §164.312(a)(2)(iv)"],
            "07": ["NIST CSF ID.RA-1", "ISO 27001 A.12.6", "HIPAA §164.308(a)(1)(ii)(A)"],
            "08": ["NIST CSF PR.AC-5", "ISO 27001 A.13.1", "HIPAA §164.312(e)(1)"],
            "09": ["NIST CSF PR.DS-2", "ISO 27001 A.13.2", "HIPAA §164.312(e)(1)"],
            "10": ["NIST CSF PR.AC-1", "ISO 27001 A.9.4", "HIPAA §164.312(d)"],
            "11": ["NIST CSF PR.AC-4", "ISO 27001 A.9.1", "HIPAA §164.312(a)(1)"],
            "12": ["NIST CSF DE.AE-3", "ISO 27001 A.12.4", "HIPAA §164.312(b)"],
            "13": ["NIST CSF PR.AT-1", "ISO 27001 A.7.2.2", "HIPAA §164.308(a)(5)"],
            "14": ["NIST CSF ID.SC-1", "ISO 27001 A.15.1", "HIPAA §164.308(b)(1)"],
            "15": ["NIST CSF RS.RP-1", "ISO 27001 A.16.1", "HIPAA §164.308(a)(6)"],
            "16": ["NIST CSF PR.IP-9", "ISO 27001 A.17.1", "HIPAA §164.308(a)(7)"],
            "17": ["NIST CSF ID.RA-5", "ISO 27001 A.8.2", "HIPAA §164.308(a)(1)(ii)(A)"],
            "18": ["NIST CSF PR.AC-2", "ISO 27001 A.11.1", "HIPAA §164.310(a)(1)"],
            "19": ["NIST CSF PR.DS-1", "ISO 27001 A.8.2", "HIPAA §164.312(a)(2)(iv)"],
        }

        # Impact descriptions per domain
        impact_descriptions: dict[str, str] = {
            "01": "Without an information protection program, the organization lacks governance over security practices, increasing exposure to regulatory penalties and data breaches.",
            "02": "Unprotected endpoints are primary attack vectors for malware and ransomware that can compromise PHI and disrupt clinical research operations.",
            "03": "Uncontrolled portable media can lead to unauthorized data exfiltration and PHI exposure outside organizational security boundaries.",
            "04": "Unsecured mobile devices accessing organizational systems create risk of PHI exposure through lost or compromised devices.",
            "05": "Wireless network vulnerabilities can provide unauthorized access to internal networks and sensitive data environments.",
            "06": "Configuration management gaps allow misconfigured systems to persist, creating exploitable vulnerabilities in the infrastructure.",
            "07": "Unpatched vulnerabilities are the most common attack vector; delayed remediation significantly increases breach probability.",
            "08": "Insufficient network protection allows lateral movement by attackers, enabling escalation from initial compromise to PHI access.",
            "09": "Unencrypted data transmission exposes PHI to interception and man-in-the-middle attacks, violating HIPAA requirements.",
            "10": "Weak password controls enable credential-based attacks, the leading cause of healthcare data breaches.",
            "11": "Inadequate access controls violate the principle of least privilege, potentially allowing unauthorized PHI access.",
            "12": "Without proper audit logging, the organization cannot detect, investigate, or respond to security incidents or demonstrate compliance.",
            "13": "Untrained employees are the weakest security link, susceptible to phishing and social engineering attacks targeting PHI.",
            "14": "Third-party risks can propagate to the organization; vendor compromises account for a significant percentage of healthcare breaches.",
            "15": "Without incident management, breaches may go undetected and uncontained, increasing the scope of PHI exposure and regulatory penalties.",
            "16": "Lack of business continuity planning can result in extended outages that disrupt patient care and research operations.",
            "17": "Without systematic risk management, the organization cannot prioritize security investments or address the most significant threats.",
            "18": "Physical security gaps can allow unauthorized physical access to servers, workstations, and network infrastructure containing PHI.",
            "19": "Data protection failures directly result in PHI breaches, regulatory penalties, and loss of patient and researcher trust.",
        }

        for m in gap_mappings:
            # Determine severity
            if m.risk_score is not None and m.risk_score >= 80.0:
                severity = GapSeverity.CRITICAL.value
                critical_count += 1
            elif m.risk_score is not None and m.risk_score >= 60.0:
                severity = GapSeverity.HIGH.value
                high_count += 1
            elif m.risk_score is not None and m.risk_score >= 40.0:
                severity = GapSeverity.MEDIUM.value
                medium_count += 1
            elif m.status == "non_compliant":
                severity = GapSeverity.HIGH.value
                high_count += 1
            else:
                severity = GapSeverity.LOW.value
                low_count += 1

            # Required maturity for compliance
            required_maturity = MaturityLevel.LEVEL_3_IMPLEMENTED.value

            # Gap description
            current_maturity_label = m.maturity_level or "not assessed"
            gap_description = (
                f"Control {m.control_ref} ({m.control_name}) is currently {m.status} "
                f"with maturity level '{current_maturity_label}'. "
                f"The required maturity for compliance is '{required_maturity}'. "
                f"Objective: {m.control_objective}"
            )

            refs = regulatory_refs.get(m.domain_id, ["HITRUST CSF v11.3"])
            impact = impact_descriptions.get(
                m.domain_id,
                "Non-compliance with this control increases organizational risk exposure.",
            )

            entries.append(GapAnalysisEntry(
                control_mapping_id=m.id,
                domain_id=m.domain_id,
                domain_name=m.domain_name,
                control_ref=m.control_ref,
                control_name=m.control_name,
                current_status=m.status,
                current_maturity=m.maturity_level,
                required_maturity=required_maturity,
                gap_severity=severity,
                risk_score=m.risk_score,
                gap_description=gap_description,
                regulatory_references=refs,
                impact_if_unresolved=impact,
            ))

        # Overall risk rating
        total_gaps = len(entries)
        if critical_count > 0:
            overall_risk = "Critical"
        elif high_count > 3:
            overall_risk = "High"
        elif high_count > 0 or medium_count > 5:
            overall_risk = "Medium"
        elif total_gaps > 0:
            overall_risk = "Low"
        else:
            overall_risk = "Minimal"

        return GapAnalysisResponse(
            org_id=org_id,
            assessment_id=assessment.id,
            csf_version=self.settings.csf_version,
            total_gaps=total_gaps,
            critical_gaps=critical_count,
            high_gaps=high_count,
            medium_gaps=medium_count,
            low_gaps=low_count,
            overall_risk_rating=overall_risk,
            entries=entries,
            analyzed_at=now,
        )
