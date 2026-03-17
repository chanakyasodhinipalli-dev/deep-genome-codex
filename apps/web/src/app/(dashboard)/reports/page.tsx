"use client";

import { useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import {
  FileBarChart,
  Plus,
  Loader2,
  Trash2,
  FileText,
  Clock,
  CheckCircle2,
  AlertCircle,
  Edit3,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  useReports,
  useDeleteReport,
  TEMPLATE_INFO,
  type ReportStatus,
} from "@/lib/api/reports";
import { EmptyState } from "@/components/shared/EmptyState";

const STATUS_CONFIG: Record<
  ReportStatus,
  { label: string; icon: typeof Clock; color: string }
> = {
  draft: {
    label: "Draft",
    icon: Edit3,
    color: "text-surface-500",
  },
  generating: {
    label: "Generating",
    icon: Loader2,
    color: "text-accent-500",
  },
  review: {
    label: "In Review",
    icon: AlertCircle,
    color: "text-yellow-500",
  },
  final: {
    label: "Final",
    icon: CheckCircle2,
    color: "text-green-500",
  },
};

export default function ReportsPage() {
  const router = useRouter();
  const { data: reports, isLoading } = useReports();
  const deleteReport = useDeleteReport();
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const handleDelete = useCallback(
    (e: React.MouseEvent, id: string) => {
      e.stopPropagation();
      setDeletingId(id);
      deleteReport.mutate(id, {
        onSettled: () => setDeletingId(null),
      });
    },
    [deleteReport]
  );

  const handleCreate = useCallback(() => {
    router.push("/reports/new");
  }, [router]);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="h-6 w-6 animate-spin text-accent-500" />
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-[var(--dgr-text)]">Reports</h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            Generate, edit, and export publication-ready research reports
          </p>
        </div>
        <button
          onClick={handleCreate}
          className="flex items-center gap-1.5 rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white hover:bg-primary-600"
        >
          <Plus className="h-4 w-4" />
          New Report
        </button>
      </div>

      {/* Reports list */}
      {!reports || reports.length === 0 ? (
        <EmptyState
          icon={FileBarChart}
          title="No reports yet"
          description="Create your first report from a completed analysis workflow or start from scratch."
          action={{ label: "Create Report", onClick: handleCreate }}
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {reports.map((report) => {
            const statusInfo = STATUS_CONFIG[report.status];
            const StatusIcon = statusInfo.icon;
            const templateInfo = TEMPLATE_INFO[report.template];

            return (
              <div
                key={report.id}
                onClick={() => router.push(`/reports/${report.id}`)}
                className="group cursor-pointer rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5 transition-colors hover:border-accent-300 dark:hover:border-accent-700"
              >
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-2">
                    <FileText className="h-5 w-5 shrink-0 text-[var(--dgr-text-secondary)]" />
                    <div>
                      <h3 className="text-sm font-semibold text-[var(--dgr-text)] line-clamp-1">
                        {report.title}
                      </h3>
                      <div className="mt-1 flex items-center gap-2 text-[10px] text-[var(--dgr-text-secondary)]">
                        <span className="rounded bg-surface-100 px-1.5 py-0.5 font-medium dark:bg-surface-800">
                          {templateInfo.label}
                        </span>
                        <span>{formatDate(report.updatedAt)}</span>
                      </div>
                    </div>
                  </div>

                  <button
                    onClick={(e) => handleDelete(e, report.id)}
                    disabled={deletingId === report.id}
                    className="hidden shrink-0 rounded-lg p-1.5 text-surface-400 hover:text-red-500 group-hover:block"
                  >
                    {deletingId === report.id ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Trash2 className="h-4 w-4" />
                    )}
                  </button>
                </div>

                <div className="mt-4 flex items-center gap-1.5">
                  <StatusIcon
                    className={cn(
                      "h-3.5 w-3.5 shrink-0",
                      statusInfo.color,
                      report.status === "generating" && "animate-spin"
                    )}
                  />
                  <span
                    className={cn("text-xs font-medium", statusInfo.color)}
                  >
                    {statusInfo.label}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
