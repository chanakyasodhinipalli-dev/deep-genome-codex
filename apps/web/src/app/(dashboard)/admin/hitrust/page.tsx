"use client";

import { useState, useCallback } from "react";
import {
  ShieldCheck,
  Loader2,
  AlertCircle,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  FileText,
  ChevronDown,
  ChevronUp,
  Download,
  Search,
  ClipboardList,
  Target,
  BarChart3,
  Calendar,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  useHITRUSTAssessment,
  useCreateHITRUSTAssessment,
  useUpdateHITRUSTAssessment,
  useComplianceDashboard,
  useControlMappings,
  useUpdateControlMapping,
  useRemediationPlan,
  useGapAnalysis,
  useGenerateComplianceReport,
  type ControlStatus,
  type MaturityLevel,
  type AssessmentStatus,
  type GapSeverity,
  type ControlMappingFilters,
} from "@/lib/api/hitrust";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";

const ASSESSMENT_STATUS_COLORS: Record<AssessmentStatus, string> = {
  not_started:
    "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400",
  in_progress:
    "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
  submitted:
    "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
  validated:
    "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
  certified:
    "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400",
};

const CONTROL_STATUS_COLORS: Record<ControlStatus, string> = {
  not_assessed:
    "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400",
  compliant:
    "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
  partially_compliant:
    "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
  non_compliant:
    "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
  not_applicable:
    "bg-surface-100 text-surface-500 dark:bg-surface-800 dark:text-surface-500",
};

const SEVERITY_COLORS: Record<GapSeverity, string> = {
  critical: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
  high: "bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400",
  medium: "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
  low: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
};

const MATURITY_LEVELS: MaturityLevel[] = [
  "policy",
  "procedure",
  "implemented",
  "measured",
  "managed",
];

const MATURITY_COLORS: Record<MaturityLevel, string> = {
  policy: "bg-red-500",
  procedure: "bg-orange-500",
  implemented: "bg-yellow-500",
  measured: "bg-blue-500",
  managed: "bg-green-500",
};

export default function AdminHITRUSTPage() {
  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
          HITRUST Compliance
        </h1>
        <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
          Manage HITRUST CSF assessment, control mappings, gap analysis, and
          remediation planning.
        </p>
      </div>

      <AssessmentOverview />
      <ComplianceDashboardSection />
      <GapAnalysisSection />
      <ControlMappingsSection />
      <RemediationPlanSection />
    </div>
  );
}

function AssessmentOverview() {
  const { data: assessment, isLoading } = useHITRUSTAssessment();
  const createAssessment = useCreateHITRUSTAssessment();
  const generateReport = useGenerateComplianceReport();
  const [showCreate, setShowCreate] = useState(false);
  const [csfVersion, setCsfVersion] = useState("11.3");
  const [assessmentType, setAssessmentType] = useState<
    "self" | "validated" | "certified"
  >("validated");
  const [assessorName, setAssessorName] = useState("");
  const [assessorOrg, setAssessorOrg] = useState("");
  const [targetDate, setTargetDate] = useState("");

  const handleCreate = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      createAssessment.mutate(
        {
          csfVersion,
          assessmentType,
          assessorName,
          assessorOrg,
          targetCompletionDate: targetDate,
        },
        {
          onSuccess: () => {
            setShowCreate(false);
            setAssessorName("");
            setAssessorOrg("");
            setTargetDate("");
          },
        }
      );
    },
    [csfVersion, assessmentType, assessorName, assessorOrg, targetDate, createAssessment]
  );

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading assessment..." />;
  }

  if (!assessment && !showCreate) {
    return (
      <EmptyState
        icon={ShieldCheck}
        title="No HITRUST Assessment"
        description="Start a HITRUST CSF assessment to evaluate your organization's compliance posture."
        action={{ label: "Create Assessment", onClick: () => setShowCreate(true) }}
      />
    );
  }

  if (showCreate && !assessment) {
    return (
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
        <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
          Create HITRUST Assessment
        </h3>
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                CSF Version
              </label>
              <select
                value={csfVersion}
                onChange={(e) => setCsfVersion(e.target.value)}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              >
                <option value="11.3">CSF v11.3</option>
                <option value="11.2">CSF v11.2</option>
                <option value="11.0">CSF v11.0</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Assessment Type
              </label>
              <select
                value={assessmentType}
                onChange={(e) =>
                  setAssessmentType(
                    e.target.value as "self" | "validated" | "certified"
                  )
                }
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              >
                <option value="self">Self-Assessment</option>
                <option value="validated">Validated Assessment</option>
                <option value="certified">Certified Assessment</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Assessor Name
              </label>
              <input
                type="text"
                value={assessorName}
                onChange={(e) => setAssessorName(e.target.value)}
                required
                placeholder="Assessor full name"
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Assessor Organization
              </label>
              <input
                type="text"
                value={assessorOrg}
                onChange={(e) => setAssessorOrg(e.target.value)}
                required
                placeholder="Assessment firm"
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Target Completion Date
              </label>
              <input
                type="date"
                value={targetDate}
                onChange={(e) => setTargetDate(e.target.value)}
                required
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
          </div>
          <div className="flex items-center gap-3">
            <button
              type="submit"
              disabled={createAssessment.isPending}
              className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
            >
              {createAssessment.isPending && (
                <Loader2 className="h-4 w-4 animate-spin" />
              )}
              Create Assessment
            </button>
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              className="rounded-lg px-4 py-2 text-sm font-medium text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
            >
              Cancel
            </button>
          </div>
          {createAssessment.isError && (
            <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
              <AlertCircle className="h-4 w-4 shrink-0" />
              Failed to create assessment. Please try again.
            </div>
          )}
        </form>
      </div>
    );
  }

  if (!assessment) return null;

  const progressPct = Math.round(
    (assessment.assessedControls / assessment.totalControls) * 100
  );

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-semibold text-[var(--dgr-text)]">
          <ShieldCheck className="inline h-4 w-4 mr-1.5" />
          Assessment Overview
        </h3>
        <button
          onClick={() => generateReport.mutate({ format: "pdf" })}
          disabled={generateReport.isPending}
          className="flex items-center gap-1.5 rounded-lg bg-primary-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-600 disabled:opacity-50"
        >
          {generateReport.isPending ? (
            <Loader2 className="h-3 w-3 animate-spin" />
          ) : (
            <Download className="h-3 w-3" />
          )}
          Generate Report
        </button>
      </div>

      {generateReport.data && (
        <div className="mb-4 flex items-center gap-2 rounded-lg bg-green-50 px-4 py-3 text-sm text-green-700 dark:bg-green-900/20 dark:text-green-400">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          Report generated.{" "}
          <a
            href={generateReport.data.downloadUrl}
            className="underline font-medium"
            target="_blank"
            rel="noopener noreferrer"
          >
            Download
          </a>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-4">
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">Status</p>
          <div className="mt-1 flex items-center gap-2">
            <span
              className={cn(
                "rounded-full px-2 py-0.5 text-xs font-medium capitalize",
                ASSESSMENT_STATUS_COLORS[assessment.status]
              )}
            >
              {assessment.status.replace("_", " ")}
            </span>
          </div>
          <p className="mt-2 text-[10px] text-[var(--dgr-text-secondary)]">
            CSF {assessment.csfVersion} | {assessment.assessmentType}
          </p>
        </div>

        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-4">
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">Assessor</p>
          <p className="mt-1 text-sm font-semibold text-[var(--dgr-text)]">
            {assessment.assessorName}
          </p>
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">
            {assessment.assessorOrg}
          </p>
        </div>

        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-4">
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">
            Maturity Score
          </p>
          <p className="mt-1 text-2xl font-bold text-[var(--dgr-text)]">
            {assessment.maturityScore.toFixed(1)}
            <span className="text-xs font-normal text-[var(--dgr-text-secondary)]">
              {" "}
              / 5.0
            </span>
          </p>
        </div>

        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-4">
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">
            Controls Assessed
          </p>
          <p className="mt-1 text-sm font-semibold text-[var(--dgr-text)]">
            {assessment.assessedControls} / {assessment.totalControls}
          </p>
          <div className="mt-2 h-2 w-full rounded-full bg-surface-200 dark:bg-surface-700">
            <div
              className="h-2 rounded-full bg-accent-500 transition-all"
              style={{ width: `${progressPct}%` }}
            />
          </div>
          <p className="mt-1 text-[10px] text-[var(--dgr-text-secondary)]">
            {progressPct}% complete
          </p>
        </div>
      </div>

      {assessment.certifiedUntil && (
        <div className="mt-3 flex items-center gap-2 text-xs text-[var(--dgr-text-secondary)]">
          <Calendar className="h-3.5 w-3.5" />
          Certified until {formatDate(assessment.certifiedUntil)}
        </div>
      )}
    </div>
  );
}

function ComplianceDashboardSection() {
  const { data: dashboard, isLoading } = useComplianceDashboard();

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading dashboard..." />;
  }

  if (!dashboard) return null;

  const controlStatuses = dashboard.controlsByStatus;
  const totalControls =
    controlStatuses.compliant +
    controlStatuses.partially_compliant +
    controlStatuses.non_compliant +
    controlStatuses.not_assessed +
    controlStatuses.not_applicable;

  const statusEntries: {
    key: string;
    count: number;
    color: string;
    bgColor: string;
  }[] = [
    {
      key: "Compliant",
      count: controlStatuses.compliant,
      color: "#22c55e",
      bgColor: "bg-green-500",
    },
    {
      key: "Partially Compliant",
      count: controlStatuses.partially_compliant,
      color: "#eab308",
      bgColor: "bg-yellow-500",
    },
    {
      key: "Non-Compliant",
      count: controlStatuses.non_compliant,
      color: "#ef4444",
      bgColor: "bg-red-500",
    },
    {
      key: "Not Assessed",
      count: controlStatuses.not_assessed,
      color: "#94a3b8",
      bgColor: "bg-surface-400",
    },
    {
      key: "Not Applicable",
      count: controlStatuses.not_applicable,
      color: "#64748b",
      bgColor: "bg-surface-500",
    },
  ];

  const maturityEntries = MATURITY_LEVELS.map((level) => ({
    level,
    count: dashboard.maturityDistribution[level],
  }));
  const maxMaturity = Math.max(...maturityEntries.map((e) => e.count), 1);

  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        {/* Controls by Status - Donut Chart */}
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            <BarChart3 className="inline h-4 w-4 mr-1.5" />
            Controls by Status
          </h3>
          <div className="flex items-center gap-6">
            {/* CSS Donut */}
            <div className="relative h-32 w-32 shrink-0">
              <svg viewBox="0 0 36 36" className="h-32 w-32 -rotate-90">
                {(() => {
                  let offset = 0;
                  return statusEntries
                    .filter((s) => s.count > 0)
                    .map((entry) => {
                      const pct = (entry.count / totalControls) * 100;
                      const dash = `${pct} ${100 - pct}`;
                      const el = (
                        <circle
                          key={entry.key}
                          cx="18"
                          cy="18"
                          r="15.915"
                          fill="none"
                          stroke={entry.color}
                          strokeWidth="3.5"
                          strokeDasharray={dash}
                          strokeDashoffset={-offset}
                          className="transition-all duration-500"
                        />
                      );
                      offset += pct;
                      return el;
                    });
                })()}
              </svg>
              <div className="absolute inset-0 flex flex-col items-center justify-center">
                <p className="text-lg font-bold text-[var(--dgr-text)]">
                  {dashboard.overallScore}%
                </p>
                <p className="text-[9px] text-[var(--dgr-text-secondary)]">
                  Score
                </p>
              </div>
            </div>
            <div className="space-y-1.5 flex-1">
              {statusEntries.map((entry) => (
                <div
                  key={entry.key}
                  className="flex items-center justify-between text-xs"
                >
                  <div className="flex items-center gap-2">
                    <div
                      className={cn("h-2.5 w-2.5 rounded-full", entry.bgColor)}
                    />
                    <span className="text-[var(--dgr-text)]">{entry.key}</span>
                  </div>
                  <span className="font-medium text-[var(--dgr-text)]">
                    {entry.count}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Maturity Level Distribution */}
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            Maturity Level Distribution
          </h3>
          <div className="space-y-3">
            {maturityEntries.map((entry) => (
              <div key={entry.level}>
                <div className="flex items-center justify-between text-xs mb-1">
                  <span className="text-[var(--dgr-text)] capitalize">
                    {entry.level}
                  </span>
                  <span className="font-medium text-[var(--dgr-text)]">
                    {entry.count}
                  </span>
                </div>
                <div className="h-3 w-full rounded-full bg-surface-200 dark:bg-surface-700">
                  <div
                    className={cn(
                      "h-3 rounded-full transition-all duration-500",
                      MATURITY_COLORS[entry.level]
                    )}
                    style={{
                      width: `${(entry.count / maxMaturity) * 100}%`,
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Domain Scores */}
      {dashboard.domainScores.length > 0 && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            Domain Scores
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--dgr-border)]">
                  <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                    Domain
                  </th>
                  <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                    Score
                  </th>
                  <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                    Max
                  </th>
                  <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                    Progress
                  </th>
                  <th className="pb-2 text-right font-medium text-[var(--dgr-text-secondary)]">
                    Controls
                  </th>
                </tr>
              </thead>
              <tbody>
                {dashboard.domainScores.map((domain) => {
                  const pct = Math.round(
                    (domain.score / domain.maxScore) * 100
                  );
                  return (
                    <tr
                      key={domain.domain}
                      className="border-b border-[var(--dgr-border)] last:border-0"
                    >
                      <td className="py-2 pr-3 font-medium text-[var(--dgr-text)]">
                        {domain.domain}
                      </td>
                      <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">
                        {domain.score}
                      </td>
                      <td className="py-2 pr-3 text-right text-[var(--dgr-text-secondary)]">
                        {domain.maxScore}
                      </td>
                      <td className="py-2 pr-3 w-40">
                        <div className="flex items-center gap-2">
                          <div className="h-2 flex-1 rounded-full bg-surface-200 dark:bg-surface-700">
                            <div
                              className={cn(
                                "h-2 rounded-full transition-all",
                                pct >= 80
                                  ? "bg-green-500"
                                  : pct >= 50
                                    ? "bg-yellow-500"
                                    : "bg-red-500"
                              )}
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                          <span className="text-[10px] text-[var(--dgr-text-secondary)] w-8 text-right">
                            {pct}%
                          </span>
                        </div>
                      </td>
                      <td className="py-2 text-right text-[var(--dgr-text-secondary)]">
                        {domain.controlCount}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

function GapAnalysisSection() {
  const { data: gaps, isLoading } = useGapAnalysis();

  if (isLoading || !gaps) return null;

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <Target className="inline h-4 w-4 mr-1.5" />
        Gap Analysis
      </h3>

      <div className="grid gap-4 sm:grid-cols-4 mb-4">
        {(["critical", "high", "medium", "low"] as const).map((severity) => (
          <div
            key={severity}
            className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center"
          >
            <p
              className={cn(
                "text-2xl font-bold",
                severity === "critical" && "text-red-600 dark:text-red-400",
                severity === "high" && "text-orange-600 dark:text-orange-400",
                severity === "medium" && "text-yellow-600 dark:text-yellow-400",
                severity === "low" && "text-blue-600 dark:text-blue-400"
              )}
            >
              {gaps.gapsBySeverity[severity]}
            </p>
            <p className="text-[10px] text-[var(--dgr-text-secondary)] capitalize mt-0.5">
              {severity}
            </p>
          </div>
        ))}
      </div>

      {gaps.topGaps.length > 0 && (
        <div className="space-y-2">
          <h4 className="text-xs font-semibold text-[var(--dgr-text-secondary)] uppercase tracking-wider">
            Top Gaps
          </h4>
          {gaps.topGaps.slice(0, 8).map((gap) => (
            <div
              key={gap.controlId}
              className="flex items-start gap-3 rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3"
            >
              <span
                className={cn(
                  "shrink-0 mt-0.5 rounded-full px-2 py-0.5 text-[10px] font-medium capitalize",
                  SEVERITY_COLORS[gap.severity]
                )}
              >
                {gap.severity}
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-xs font-medium text-[var(--dgr-text)]">
                  {gap.controlId}: {gap.controlName}
                </p>
                <p className="text-[10px] text-[var(--dgr-text-secondary)] mt-0.5">
                  {gap.description}
                </p>
                <p className="text-[10px] text-[var(--dgr-text-secondary)] mt-0.5">
                  <span className="font-medium">Impact:</span> {gap.impact}
                </p>
              </div>
              <span className="shrink-0 text-[10px] text-[var(--dgr-text-secondary)]">
                {gap.domain}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function ControlMappingsSection() {
  const { data: assessment } = useHITRUSTAssessment();
  const [filters, setFilters] = useState<ControlMappingFilters>({});
  const [searchInput, setSearchInput] = useState("");
  const { data: controls, isLoading } = useControlMappings(
    assessment?.id,
    filters
  );
  const updateMapping = useUpdateControlMapping();
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const handleSearch = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      setFilters((f) => ({ ...f, search: searchInput || undefined }));
    },
    [searchInput]
  );

  if (!assessment) return null;

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <ClipboardList className="inline h-4 w-4 mr-1.5" />
        Control Mappings
      </h3>

      {/* Filters */}
      <div className="flex flex-wrap gap-3 mb-4">
        <form onSubmit={handleSearch} className="flex gap-2">
          <div className="relative">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[var(--dgr-text-secondary)]" />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search controls..."
              className="w-48 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] pl-8 pr-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
          </div>
        </form>

        <select
          value={filters.category || ""}
          onChange={(e) =>
            setFilters((f) => ({
              ...f,
              category: e.target.value || undefined,
            }))
          }
          className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
        >
          <option value="">All Categories</option>
          <option value="access_control">Access Control</option>
          <option value="risk_management">Risk Management</option>
          <option value="information_protection">Information Protection</option>
          <option value="incident_management">Incident Management</option>
          <option value="business_continuity">Business Continuity</option>
          <option value="compliance">Compliance</option>
          <option value="asset_management">Asset Management</option>
          <option value="human_resources">Human Resources</option>
          <option value="physical_security">Physical Security</option>
          <option value="third_party">Third Party</option>
        </select>

        <select
          value={filters.status || ""}
          onChange={(e) =>
            setFilters((f) => ({
              ...f,
              status: (e.target.value as ControlStatus) || undefined,
            }))
          }
          className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
        >
          <option value="">All Statuses</option>
          <option value="compliant">Compliant</option>
          <option value="partially_compliant">Partially Compliant</option>
          <option value="non_compliant">Non-Compliant</option>
          <option value="not_assessed">Not Assessed</option>
          <option value="not_applicable">Not Applicable</option>
        </select>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center py-8">
          <Loader2 className="h-5 w-5 animate-spin text-accent-500" />
        </div>
      ) : !controls || controls.length === 0 ? (
        <p className="py-4 text-center text-xs text-[var(--dgr-text-secondary)]">
          No controls found matching your filters.
        </p>
      ) : (
        <div className="space-y-1">
          {controls.map((ctrl) => {
            const isExpanded = expandedId === ctrl.id;
            return (
              <div
                key={ctrl.id}
                className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)]"
              >
                <button
                  onClick={() => setExpandedId(isExpanded ? null : ctrl.id)}
                  className="flex w-full items-center justify-between px-3 py-2.5 text-left"
                >
                  <div className="flex items-center gap-3 min-w-0 flex-1">
                    <span className="shrink-0 font-mono text-[10px] text-[var(--dgr-text-secondary)]">
                      {ctrl.controlId}
                    </span>
                    <span className="text-xs font-medium text-[var(--dgr-text)] truncate">
                      {ctrl.controlName}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0 ml-3">
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-[10px] font-medium capitalize",
                        CONTROL_STATUS_COLORS[ctrl.status]
                      )}
                    >
                      {ctrl.status.replace("_", " ")}
                    </span>
                    {ctrl.maturityLevel && (
                      <span className="text-[10px] text-[var(--dgr-text-secondary)] capitalize">
                        {ctrl.maturityLevel}
                      </span>
                    )}
                    {isExpanded ? (
                      <ChevronUp className="h-3.5 w-3.5 text-[var(--dgr-text-secondary)]" />
                    ) : (
                      <ChevronDown className="h-3.5 w-3.5 text-[var(--dgr-text-secondary)]" />
                    )}
                  </div>
                </button>

                {isExpanded && (
                  <div className="border-t border-[var(--dgr-border)] px-3 py-3 space-y-3 animate-fade-in">
                    <div className="grid gap-3 sm:grid-cols-2">
                      <div>
                        <p className="text-[10px] text-[var(--dgr-text-secondary)] mb-1">
                          Category
                        </p>
                        <p className="text-xs text-[var(--dgr-text)] capitalize">
                          {ctrl.category.replace("_", " ")}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] text-[var(--dgr-text-secondary)] mb-1">
                          Domain
                        </p>
                        <p className="text-xs text-[var(--dgr-text)]">
                          {ctrl.domain}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] text-[var(--dgr-text-secondary)] mb-1">
                          Score
                        </p>
                        <p className="text-xs text-[var(--dgr-text)]">
                          {ctrl.score} / {ctrl.maxScore}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] text-[var(--dgr-text-secondary)] mb-1">
                          Evidence
                        </p>
                        <p className="text-xs text-[var(--dgr-text)]">
                          {ctrl.evidenceCount} item(s)
                        </p>
                      </div>
                    </div>

                    {ctrl.mappedFrameworks.length > 0 && (
                      <div>
                        <p className="text-[10px] text-[var(--dgr-text-secondary)] mb-1">
                          Mapped Frameworks
                        </p>
                        <div className="flex flex-wrap gap-1">
                          {ctrl.mappedFrameworks.map((fw) => (
                            <span
                              key={fw}
                              className="rounded bg-primary-100 px-1.5 py-0.5 text-[9px] text-primary-700 dark:bg-primary-900/30 dark:text-primary-400"
                            >
                              {fw}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Inline edit */}
                    <div className="grid gap-3 sm:grid-cols-2 pt-2 border-t border-[var(--dgr-border)]">
                      <div>
                        <label className="text-[10px] text-[var(--dgr-text-secondary)] mb-1 block">
                          Update Status
                        </label>
                        <select
                          value={ctrl.status}
                          onChange={(e) =>
                            updateMapping.mutate({
                              mappingId: ctrl.id,
                              status: e.target.value as ControlStatus,
                            })
                          }
                          className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-2 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                        >
                          <option value="not_assessed">Not Assessed</option>
                          <option value="compliant">Compliant</option>
                          <option value="partially_compliant">
                            Partially Compliant
                          </option>
                          <option value="non_compliant">Non-Compliant</option>
                          <option value="not_applicable">Not Applicable</option>
                        </select>
                      </div>
                      <div>
                        <label className="text-[10px] text-[var(--dgr-text-secondary)] mb-1 block">
                          Update Maturity
                        </label>
                        <select
                          value={ctrl.maturityLevel || ""}
                          onChange={(e) =>
                            updateMapping.mutate({
                              mappingId: ctrl.id,
                              maturityLevel:
                                (e.target.value as MaturityLevel) || undefined,
                            })
                          }
                          className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-2 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                        >
                          <option value="">Not Set</option>
                          <option value="policy">Policy</option>
                          <option value="procedure">Procedure</option>
                          <option value="implemented">Implemented</option>
                          <option value="measured">Measured</option>
                          <option value="managed">Managed</option>
                        </select>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

function RemediationPlanSection() {
  const { data: plan, isLoading } = useRemediationPlan();
  const [showAll, setShowAll] = useState(false);

  if (isLoading || !plan) return null;

  const displayItems = showAll ? plan.items : plan.items.slice(0, 10);

  const REMEDIATION_STATUS_COLORS: Record<string, string> = {
    open: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
    in_progress:
      "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
    completed:
      "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
    deferred:
      "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400",
  };

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <FileText className="inline h-4 w-4 mr-1.5" />
        Remediation Plan
      </h3>

      <div className="grid gap-3 sm:grid-cols-4 mb-4">
        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center">
          <p className="text-lg font-bold text-red-600 dark:text-red-400">
            {plan.totalOpen}
          </p>
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">Open</p>
        </div>
        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center">
          <p className="text-lg font-bold text-blue-600 dark:text-blue-400">
            {plan.totalInProgress}
          </p>
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">
            In Progress
          </p>
        </div>
        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center">
          <p className="text-lg font-bold text-green-600 dark:text-green-400">
            {plan.totalCompleted}
          </p>
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">
            Completed
          </p>
        </div>
        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center">
          <p className="text-lg font-bold text-surface-600 dark:text-surface-400">
            {plan.totalDeferred}
          </p>
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">
            Deferred
          </p>
        </div>
      </div>

      {/* Timeline view */}
      <div className="space-y-3">
        {displayItems.map((item, idx) => (
          <div key={item.id} className="flex gap-3">
            <div className="flex flex-col items-center">
              <div
                className={cn(
                  "h-3 w-3 rounded-full shrink-0",
                  item.status === "completed"
                    ? "bg-green-500"
                    : item.status === "in_progress"
                      ? "bg-blue-500"
                      : item.status === "deferred"
                        ? "bg-surface-400"
                        : "bg-red-500"
                )}
              />
              {idx < displayItems.length - 1 && (
                <div className="w-px flex-1 bg-[var(--dgr-border)] mt-1" />
              )}
            </div>
            <div className="flex-1 pb-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-xs font-medium text-[var(--dgr-text)]">
                    {item.controlId}: {item.controlName}
                  </p>
                  <p className="text-[10px] text-[var(--dgr-text-secondary)] mt-0.5">
                    {item.description}
                  </p>
                  <p className="text-[10px] text-[var(--dgr-text-secondary)] mt-0.5">
                    {item.recommendation}
                  </p>
                </div>
                <div className="flex flex-col items-end gap-1 shrink-0">
                  <span
                    className={cn(
                      "rounded-full px-2 py-0.5 text-[10px] font-medium capitalize",
                      SEVERITY_COLORS[item.severity]
                    )}
                  >
                    {item.severity}
                  </span>
                  <span
                    className={cn(
                      "rounded-full px-2 py-0.5 text-[10px] font-medium capitalize",
                      REMEDIATION_STATUS_COLORS[item.status]
                    )}
                  >
                    {item.status.replace("_", " ")}
                  </span>
                </div>
              </div>
              <div className="flex items-center gap-3 mt-1 text-[10px] text-[var(--dgr-text-secondary)]">
                <span>Due: {formatDate(item.dueDate)}</span>
                {item.assignee && <span>Assignee: {item.assignee}</span>}
                {item.completedAt && (
                  <span>Completed: {formatDate(item.completedAt)}</span>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>

      {plan.items.length > 10 && (
        <button
          onClick={() => setShowAll(!showAll)}
          className="mt-2 text-xs font-medium text-accent-500 hover:text-accent-400"
        >
          {showAll
            ? "Show Less"
            : `Show All ${plan.items.length} Items`}
        </button>
      )}
    </div>
  );
}
