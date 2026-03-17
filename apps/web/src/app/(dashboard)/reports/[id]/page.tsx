"use client";

import { useParams, useRouter } from "next/navigation";
import { ArrowLeft, Loader2, XCircle } from "lucide-react";
import { useReport } from "@/lib/api/reports";
import { ReportBuilder } from "@/components/report/ReportBuilder";
import { EmptyState } from "@/components/shared/EmptyState";

export default function ReportEditorPage() {
  const params = useParams();
  const router = useRouter();
  const reportId = params.id as string;

  // Handle "new" report case
  const isNew = reportId === "new";
  const { data: report, isLoading } = useReport(isNew ? "" : reportId);

  if (isNew) {
    return (
      <div className="flex h-[calc(100vh-8rem)] flex-col space-y-4 animate-fade-in">
        <button
          onClick={() => router.push("/reports")}
          className="flex items-center gap-1 text-sm text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Reports
        </button>
        <ReportBuilder className="flex-1" />
      </div>
    );
  }

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-20">
        <Loader2 className="h-6 w-6 animate-spin text-accent-500" />
      </div>
    );
  }

  if (!report) {
    return (
      <EmptyState
        icon={XCircle}
        title="Report not found"
        description="The report you are looking for does not exist or has been deleted."
        action={{
          label: "Back to Reports",
          onClick: () => router.push("/reports"),
        }}
      />
    );
  }

  return (
    <div className="flex h-[calc(100vh-8rem)] flex-col space-y-4 animate-fade-in">
      <button
        onClick={() => router.push("/reports")}
        className="flex items-center gap-1 text-sm text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Reports
      </button>

      <ReportBuilder
        reportId={report.id}
        workflowId={report.workflowId ?? undefined}
        initialContent={report.markdownContent}
        initialSections={report.sections}
        initialTemplate={report.template}
        initialTitle={report.title}
        className="flex-1"
      />
    </div>
  );
}
