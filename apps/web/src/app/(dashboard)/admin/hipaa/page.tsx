"use client";

import { useState, useCallback } from "react";
import {
  HeartPulse,
  Loader2,
  AlertCircle,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Shield,
  Lock,
  FileText,
  Database,
  ChevronLeft,
  ChevronRight,
  Clock,
  Eye,
  X,
  KeyRound,
  RotateCw,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  useBAA,
  useCreateBAA,
  useUpdateBAA,
  useComplianceStatus,
  usePHIAccessLog,
  useEncryptionStatus,
  useDataInventory,
  type BAAStatus,
} from "@/lib/api/hipaa";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";

const STATUS_ICON: Record<
  "compliant" | "partial" | "non_compliant" | "not_applicable",
  { icon: typeof CheckCircle2; color: string; bg: string }
> = {
  compliant: {
    icon: CheckCircle2,
    color: "text-green-500",
    bg: "bg-green-100 dark:bg-green-900/30",
  },
  partial: {
    icon: AlertTriangle,
    color: "text-yellow-500",
    bg: "bg-yellow-100 dark:bg-yellow-900/30",
  },
  non_compliant: {
    icon: XCircle,
    color: "text-red-500",
    bg: "bg-red-100 dark:bg-red-900/30",
  },
  not_applicable: {
    icon: Shield,
    color: "text-surface-400",
    bg: "bg-surface-100 dark:bg-surface-800",
  },
};

const BAA_STATUS_COLORS: Record<BAAStatus, string> = {
  draft:
    "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400",
  pending_review:
    "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
  active:
    "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
  expired:
    "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
  terminated:
    "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
};

export default function AdminHIPAAPage() {
  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
          HIPAA Compliance
        </h1>
        <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
          Monitor compliance status, manage BAAs, and track PHI access.
        </p>
      </div>

      <ComplianceOverview />
      <BAASection />
      <EncryptionSection />
      <PHIAccessLogSection />
      <DataInventorySection />
    </div>
  );
}

function ComplianceOverview() {
  const { data: compliance, isLoading } = useComplianceStatus();

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading compliance..." />;
  }

  if (!compliance) {
    return (
      <EmptyState
        icon={Shield}
        title="Compliance data unavailable"
        description="Unable to load compliance status. Please try again later."
      />
    );
  }

  const overallCfg = STATUS_ICON[compliance.overallStatus];
  const OverallIcon = overallCfg.icon;

  const categoryGroups = compliance.requirements.reduce(
    (acc, req) => {
      if (!acc[req.category]) acc[req.category] = [];
      acc[req.category].push(req);
      return acc;
    },
    {} as Record<string, typeof compliance.requirements>
  );

  return (
    <div className="space-y-4">
      {/* Overall status */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-xs font-semibold text-[var(--dgr-text-secondary)] mb-3">
            Overall Compliance
          </h3>
          <div className="flex items-center gap-3">
            <div
              className={cn(
                "flex h-12 w-12 items-center justify-center rounded-xl",
                overallCfg.bg
              )}
            >
              <OverallIcon className={cn("h-6 w-6", overallCfg.color)} />
            </div>
            <div>
              <p className="text-2xl font-bold text-[var(--dgr-text)]">
                {compliance.overallScore}%
              </p>
              <p className="text-xs text-[var(--dgr-text-secondary)] capitalize">
                {compliance.overallStatus.replace("_", " ")}
              </p>
            </div>
          </div>
        </div>
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-xs font-semibold text-[var(--dgr-text-secondary)] mb-3">
            Last Full Audit
          </h3>
          <p className="text-sm font-semibold text-[var(--dgr-text)]">
            {formatDate(compliance.lastFullAuditAt)}
          </p>
          <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
            Next: {formatDate(compliance.nextAuditDue)}
          </p>
        </div>
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-xs font-semibold text-[var(--dgr-text-secondary)] mb-3">
            Open Remediations
          </h3>
          <p
            className={cn(
              "text-2xl font-bold",
              compliance.openRemediations > 0
                ? "text-red-600 dark:text-red-400"
                : "text-green-600 dark:text-green-400"
            )}
          >
            {compliance.openRemediations}
          </p>
          <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
            items requiring attention
          </p>
        </div>
      </div>

      {/* Requirements by category */}
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
        <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
          Compliance Requirements
        </h3>
        <div className="space-y-4">
          {Object.entries(categoryGroups).map(([category, requirements]) => (
            <div key={category}>
              <h4 className="text-xs font-semibold text-[var(--dgr-text-secondary)] uppercase tracking-wider mb-2">
                {category}
              </h4>
              <div className="space-y-1">
                {requirements.map((req) => {
                  const cfg = STATUS_ICON[req.status];
                  const Icon = cfg.icon;
                  return (
                    <div
                      key={req.id}
                      className="flex items-center justify-between rounded-lg px-3 py-2 text-xs hover:bg-surface-100 dark:hover:bg-surface-800"
                    >
                      <div className="flex items-center gap-2 flex-1 min-w-0">
                        <Icon
                          className={cn("h-4 w-4 shrink-0", cfg.color)}
                        />
                        <div className="min-w-0 flex-1">
                          <p className="font-medium text-[var(--dgr-text)] truncate">
                            {req.requirement}
                          </p>
                          <p className="text-[10px] text-[var(--dgr-text-secondary)] truncate">
                            {req.description}
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-2 shrink-0 ml-3">
                        {req.remediationDue && (
                          <span className="text-[10px] text-red-500">
                            Due: {formatDate(req.remediationDue)}
                          </span>
                        )}
                        <span
                          className={cn(
                            "rounded-full px-2 py-0.5 text-[10px] font-medium capitalize",
                            req.status === "compliant" &&
                              "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
                            req.status === "partial" &&
                              "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
                            req.status === "non_compliant" &&
                              "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
                            req.status === "not_applicable" &&
                              "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400"
                          )}
                        >
                          {req.status.replace("_", " ")}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function BAASection() {
  const { data: baa, isLoading } = useBAA();
  const createBAA = useCreateBAA();
  const updateBAA = useUpdateBAA();
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [coveredEntity, setCoveredEntity] = useState("");
  const [businessAssociate, setBusinessAssociate] = useState("");
  const [effectiveDate, setEffectiveDate] = useState("");
  const [expirationDate, setExpirationDate] = useState("");

  const handleCreate = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      createBAA.mutate(
        {
          coveredEntity,
          businessAssociate,
          effectiveDate,
          expirationDate,
          permittedUses: [
            "Treatment",
            "Payment",
            "Health Care Operations",
          ],
          permittedDisclosures: [
            "As required by law",
            "For public health activities",
          ],
          safeguards: [
            "Encryption at rest and in transit",
            "Access controls and audit logging",
            "Employee training",
            "Incident response procedures",
          ],
          breachNotificationPeriodDays: 60,
        },
        {
          onSuccess: () => {
            setShowCreateForm(false);
            setCoveredEntity("");
            setBusinessAssociate("");
            setEffectiveDate("");
            setExpirationDate("");
          },
        }
      );
    },
    [
      coveredEntity,
      businessAssociate,
      effectiveDate,
      expirationDate,
      createBAA,
    ]
  );

  if (isLoading) {
    return null;
  }

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-semibold text-[var(--dgr-text)]">
          <FileText className="inline h-4 w-4 mr-1.5" />
          Business Associate Agreement (BAA)
        </h3>
        {!baa && (
          <button
            onClick={() => setShowCreateForm(true)}
            className="flex items-center gap-1 rounded-lg bg-primary-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-600"
          >
            Create BAA
          </button>
        )}
      </div>

      {baa ? (
        <div className="space-y-3">
          <div className="flex items-center gap-3">
            <span
              className={cn(
                "rounded-full px-2.5 py-0.5 text-xs font-medium capitalize",
                BAA_STATUS_COLORS[baa.status]
              )}
            >
              {baa.status.replace("_", " ")}
            </span>
            {baa.signedAt && (
              <span className="text-xs text-[var(--dgr-text-secondary)]">
                Signed: {formatDate(baa.signedAt)}
              </span>
            )}
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
              <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                Covered Entity
              </p>
              <p className="text-xs font-medium text-[var(--dgr-text)]">
                {baa.coveredEntity}
              </p>
            </div>
            <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
              <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                Business Associate
              </p>
              <p className="text-xs font-medium text-[var(--dgr-text)]">
                {baa.businessAssociate}
              </p>
            </div>
            <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
              <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                Effective Date
              </p>
              <p className="text-xs font-medium text-[var(--dgr-text)]">
                {formatDate(baa.effectiveDate)}
              </p>
            </div>
            <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
              <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                Expiration Date
              </p>
              <p className="text-xs font-medium text-[var(--dgr-text)]">
                {formatDate(baa.expirationDate)}
              </p>
            </div>
          </div>

          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] font-medium text-[var(--dgr-text-secondary)] mb-1">
              Safeguards
            </p>
            <div className="flex flex-wrap gap-1.5">
              {baa.safeguards.map((safeguard, idx) => (
                <span
                  key={idx}
                  className="rounded bg-green-100 px-2 py-0.5 text-[10px] text-green-700 dark:bg-green-900/30 dark:text-green-400"
                >
                  {safeguard}
                </span>
              ))}
            </div>
          </div>

          {baa.status === "draft" && (
            <button
              onClick={() =>
                updateBAA.mutate({
                  id: baa.id,
                  status: "pending_review",
                })
              }
              disabled={updateBAA.isPending}
              className="flex items-center gap-1 rounded-lg bg-accent-600 px-4 py-2 text-xs font-medium text-white hover:bg-accent-700 disabled:opacity-50"
            >
              {updateBAA.isPending && (
                <Loader2 className="h-3 w-3 animate-spin" />
              )}
              Submit for Review
            </button>
          )}
        </div>
      ) : showCreateForm ? (
        <form onSubmit={handleCreate} className="space-y-3 animate-fade-in">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Covered Entity
              </label>
              <input
                type="text"
                value={coveredEntity}
                onChange={(e) => setCoveredEntity(e.target.value)}
                required
                placeholder="Healthcare organization name"
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Business Associate
              </label>
              <input
                type="text"
                value={businessAssociate}
                onChange={(e) => setBusinessAssociate(e.target.value)}
                required
                placeholder="AI.MeD Technologies"
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Effective Date
              </label>
              <input
                type="date"
                value={effectiveDate}
                onChange={(e) => setEffectiveDate(e.target.value)}
                required
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Expiration Date
              </label>
              <input
                type="date"
                value={expirationDate}
                onChange={(e) => setExpirationDate(e.target.value)}
                required
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
          </div>
          <div className="flex items-center gap-3">
            <button
              type="submit"
              disabled={createBAA.isPending}
              className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
            >
              {createBAA.isPending && (
                <Loader2 className="h-4 w-4 animate-spin" />
              )}
              Create BAA
            </button>
            <button
              type="button"
              onClick={() => setShowCreateForm(false)}
              className="rounded-lg px-4 py-2 text-sm font-medium text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
            >
              Cancel
            </button>
          </div>
          {createBAA.isError && (
            <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
              <AlertCircle className="h-4 w-4 shrink-0" />
              Failed to create BAA. Please try again.
            </div>
          )}
        </form>
      ) : (
        <p className="text-xs text-[var(--dgr-text-secondary)]">
          No BAA on file. Create one to formalize data handling requirements.
        </p>
      )}
    </div>
  );
}

function EncryptionSection() {
  const { data: encryption, isLoading } = useEncryptionStatus();

  if (isLoading || !encryption) return null;

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <Lock className="inline h-4 w-4 mr-1.5" />
        Encryption Status
      </h3>

      <div className="grid gap-4 sm:grid-cols-3">
        {/* At rest */}
        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-4">
          <div className="flex items-center justify-between mb-2">
            <h4 className="text-xs font-semibold text-[var(--dgr-text)]">
              At Rest
            </h4>
            {encryption.atRestEncryption.enabled ? (
              <CheckCircle2 className="h-4 w-4 text-green-500" />
            ) : (
              <XCircle className="h-4 w-4 text-red-500" />
            )}
          </div>
          <div className="space-y-1 text-[10px]">
            <div className="flex justify-between">
              <span className="text-[var(--dgr-text-secondary)]">
                Algorithm
              </span>
              <span className="font-medium text-[var(--dgr-text)]">
                {encryption.atRestEncryption.algorithm}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--dgr-text-secondary)]">
                Key Provider
              </span>
              <span className="font-medium text-[var(--dgr-text)]">
                {encryption.atRestEncryption.keyProvider}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--dgr-text-secondary)]">
                <KeyRound className="inline h-3 w-3 mr-0.5" />
                CMK
              </span>
              <span className="font-mono text-[9px] text-[var(--dgr-text)]">
                {encryption.atRestEncryption.cmkId.slice(0, 12)}...
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--dgr-text-secondary)]">
                <RotateCw className="inline h-3 w-3 mr-0.5" />
                Last Rotated
              </span>
              <span className="text-[var(--dgr-text)]">
                {formatDate(encryption.atRestEncryption.lastRotatedAt)}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--dgr-text-secondary)]">
                Auto-Rotation
              </span>
              <span
                className={
                  encryption.atRestEncryption.autoRotationEnabled
                    ? "text-green-500"
                    : "text-red-500"
                }
              >
                {encryption.atRestEncryption.autoRotationEnabled
                  ? `Every ${encryption.atRestEncryption.rotationPeriodDays}d`
                  : "Disabled"}
              </span>
            </div>
          </div>
        </div>

        {/* In transit */}
        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-4">
          <div className="flex items-center justify-between mb-2">
            <h4 className="text-xs font-semibold text-[var(--dgr-text)]">
              In Transit
            </h4>
            {encryption.inTransitEncryption.enabled ? (
              <CheckCircle2 className="h-4 w-4 text-green-500" />
            ) : (
              <XCircle className="h-4 w-4 text-red-500" />
            )}
          </div>
          <div className="space-y-1 text-[10px]">
            <div className="flex justify-between">
              <span className="text-[var(--dgr-text-secondary)]">
                TLS Version
              </span>
              <span className="font-medium text-[var(--dgr-text)]">
                {encryption.inTransitEncryption.tlsVersion}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--dgr-text-secondary)]">
                Certificate Expiry
              </span>
              <span className="text-[var(--dgr-text)]">
                {formatDate(encryption.inTransitEncryption.certificateExpiry)}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--dgr-text-secondary)]">HSTS</span>
              <span
                className={
                  encryption.inTransitEncryption.hsts
                    ? "text-green-500"
                    : "text-red-500"
                }
              >
                {encryption.inTransitEncryption.hsts
                  ? "Enabled"
                  : "Disabled"}
              </span>
            </div>
          </div>
        </div>

        {/* Field-level */}
        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-4">
          <div className="flex items-center justify-between mb-2">
            <h4 className="text-xs font-semibold text-[var(--dgr-text)]">
              Field-Level
            </h4>
            {encryption.fieldLevelEncryption.enabled ? (
              <CheckCircle2 className="h-4 w-4 text-green-500" />
            ) : (
              <XCircle className="h-4 w-4 text-red-500" />
            )}
          </div>
          <div className="space-y-1 text-[10px]">
            <div className="flex justify-between">
              <span className="text-[var(--dgr-text-secondary)]">
                Algorithm
              </span>
              <span className="font-medium text-[var(--dgr-text)]">
                {encryption.fieldLevelEncryption.algorithm}
              </span>
            </div>
            <div>
              <span className="text-[var(--dgr-text-secondary)]">
                Encrypted Fields
              </span>
              <div className="mt-1 flex flex-wrap gap-1">
                {encryption.fieldLevelEncryption.encryptedFields.map(
                  (field) => (
                    <span
                      key={field}
                      className="rounded bg-primary-100 px-1.5 py-0.5 text-[9px] text-primary-700 dark:bg-primary-900/30 dark:text-primary-400"
                    >
                      {field}
                    </span>
                  )
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function PHIAccessLogSection() {
  const [page, setPage] = useState(1);
  const { data, isLoading } = usePHIAccessLog(page, 15);

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <Eye className="inline h-4 w-4 mr-1.5" />
        PHI Access Log
      </h3>

      {isLoading ? (
        <div className="flex items-center justify-center py-8">
          <Loader2 className="h-5 w-5 animate-spin text-accent-500" />
        </div>
      ) : !data || data.items.length === 0 ? (
        <p className="py-4 text-center text-xs text-[var(--dgr-text-secondary)]">
          No PHI access events recorded.
        </p>
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--dgr-border)]">
                  <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                    Time
                  </th>
                  <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                    User
                  </th>
                  <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                    Action
                  </th>
                  <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                    Resource
                  </th>
                  <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                    Reason
                  </th>
                  <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                    IP
                  </th>
                  <th className="pb-2 text-center font-medium text-[var(--dgr-text-secondary)]">
                    Granted
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((entry) => (
                  <tr
                    key={entry.id}
                    className="border-b border-[var(--dgr-border)] last:border-0"
                  >
                    <td className="py-2 pr-3 text-[var(--dgr-text-secondary)] whitespace-nowrap">
                      <Clock className="inline h-3 w-3 mr-0.5" />
                      {formatDate(entry.createdAt)}
                    </td>
                    <td className="py-2 pr-3 font-medium text-[var(--dgr-text)]">
                      {entry.userName}
                    </td>
                    <td className="py-2 pr-3 text-[var(--dgr-text)]">
                      {entry.action}
                    </td>
                    <td className="py-2 pr-3">
                      <span className="rounded bg-surface-100 px-1.5 py-0.5 text-[10px] text-[var(--dgr-text)] dark:bg-surface-800">
                        {entry.resourceType}:{entry.resourceId}
                      </span>
                    </td>
                    <td className="py-2 pr-3 text-[var(--dgr-text-secondary)] max-w-[120px] truncate">
                      {entry.accessReason}
                    </td>
                    <td className="py-2 pr-3 font-mono text-[10px] text-[var(--dgr-text-secondary)]">
                      {entry.ipAddress}
                    </td>
                    <td className="py-2 text-center">
                      {entry.accessGranted ? (
                        <CheckCircle2 className="inline h-3.5 w-3.5 text-green-500" />
                      ) : (
                        <XCircle className="inline h-3.5 w-3.5 text-red-500" />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {data.total > data.pageSize && (
            <div className="flex items-center justify-between mt-3 pt-3 border-t border-[var(--dgr-border)]">
              <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                {(page - 1) * data.pageSize + 1}-
                {Math.min(page * data.pageSize, data.total)} of {data.total}
              </p>
              <div className="flex items-center gap-1">
                <button
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                  className="rounded p-1 text-[var(--dgr-text-secondary)] hover:bg-surface-100 disabled:opacity-50 dark:hover:bg-surface-800"
                >
                  <ChevronLeft className="h-4 w-4" />
                </button>
                <span className="px-2 text-[10px] text-[var(--dgr-text)]">
                  {page}
                </span>
                <button
                  onClick={() => setPage((p) => p + 1)}
                  disabled={!data.hasMore}
                  className="rounded p-1 text-[var(--dgr-text-secondary)] hover:bg-surface-100 disabled:opacity-50 dark:hover:bg-surface-800"
                >
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function DataInventorySection() {
  const { data: inventory, isLoading } = useDataInventory();

  if (isLoading || !inventory) return null;

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <Database className="inline h-4 w-4 mr-1.5" />
        Data Inventory
      </h3>

      {inventory.length === 0 ? (
        <p className="py-4 text-center text-xs text-[var(--dgr-text-secondary)]">
          No data inventory items.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-[var(--dgr-border)]">
                <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                  Category
                </th>
                <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                  Data Type
                </th>
                <th className="pb-2 pr-3 text-center font-medium text-[var(--dgr-text-secondary)]">
                  PHI
                </th>
                <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                  Storage
                </th>
                <th className="pb-2 pr-3 text-center font-medium text-[var(--dgr-text-secondary)]">
                  Encrypted
                </th>
                <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                  Retention
                </th>
                <th className="pb-2 text-left font-medium text-[var(--dgr-text-secondary)]">
                  Last Audit
                </th>
              </tr>
            </thead>
            <tbody>
              {inventory.map((item) => (
                <tr
                  key={item.id}
                  className="border-b border-[var(--dgr-border)] last:border-0"
                >
                  <td className="py-2 pr-3 font-medium text-[var(--dgr-text)]">
                    {item.category}
                  </td>
                  <td className="py-2 pr-3 text-[var(--dgr-text)]">
                    {item.dataType}
                  </td>
                  <td className="py-2 pr-3 text-center">
                    {item.containsPhi ? (
                      <span className="rounded-full bg-red-100 px-2 py-0.5 text-[10px] font-medium text-red-700 dark:bg-red-900/30 dark:text-red-400">
                        PHI
                      </span>
                    ) : (
                      <span className="text-[10px] text-[var(--dgr-text-secondary)]">
                        No
                      </span>
                    )}
                  </td>
                  <td className="py-2 pr-3 text-[var(--dgr-text-secondary)]">
                    {item.storageLocation}
                  </td>
                  <td className="py-2 pr-3 text-center">
                    {item.encryptionStatus === "encrypted" ? (
                      <Lock className="inline h-3.5 w-3.5 text-green-500" />
                    ) : (
                      <AlertTriangle className="inline h-3.5 w-3.5 text-red-500" />
                    )}
                  </td>
                  <td className="py-2 pr-3 text-right text-[var(--dgr-text-secondary)]">
                    {item.retentionPeriodDays}d
                  </td>
                  <td className="py-2 text-[var(--dgr-text-secondary)]">
                    {formatDate(item.lastAuditedAt)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
