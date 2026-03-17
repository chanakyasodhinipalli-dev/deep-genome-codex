"use client";

import { useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowLeft,
  XCircle,
  Play,
  Download,
  Clock,
  CheckCircle2,
  Loader2,
  BookOpen,
  GitBranch,
  List,
} from "lucide-react";
import {
  useWorkflow,
  useCancelWorkflow,
  useResumeWorkflow,
  AGENT_LABELS,
} from "@/lib/api/workflows";
import { WorkflowProgress } from "@/components/workflow/WorkflowProgress";
import { WorkflowPanel } from "@/components/workflow/WorkflowPanel";
import { LoadingScreen, Spinner } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";
import { cn, formatDate } from "@/lib/utils";

type ViewMode = "pipeline" | "dag";

export default function WorkflowDetailPage() {
  const params = useParams();
  const router = useRouter();
  const workflowId = params.id as string;
  const { data: workflow, isLoading } = useWorkflow(workflowId);
  const cancelWorkflow = useCancelWorkflow();
  const resumeWorkflow = useResumeWorkflow(workflowId);
  const [viewMode, setViewMode] = useState<ViewMode>("pipeline");

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading workflow..." />;
  }

  if (!workflow) {
    return (
      <EmptyState
        icon={XCircle}
        title="Workflow not found"
        description="The workflow you are looking for does not exist."
      />
    );
  }

  const isTerminal = ["completed", "failed", "cancelled"].includes(
    workflow.status
  );

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div>
        <button
          onClick={() => router.push("/analyses")}
          className="mb-4 flex items-center gap-1 text-sm text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Analyses
        </button>
        <div className="flex items-start justify-between">
          <div className="flex-1">
            <div className="flex items-center gap-3">
              {workflow.status === "running" ? (
                <Loader2 className="h-6 w-6 animate-spin text-accent-500" />
              ) : workflow.status === "completed" ? (
                <CheckCircle2 className="h-6 w-6 text-green-500" />
              ) : workflow.status === "failed" ? (
                <XCircle className="h-6 w-6 text-red-500" />
              ) : (
                <Clock className="h-6 w-6 text-surface-400" />
              )}
              <h1 className="text-xl font-bold text-[var(--dgr-text)]">
                {workflow.question}
              </h1>
            </div>
            <div className="mt-2 flex items-center gap-4 text-sm text-[var(--dgr-text-secondary)]">
              <span>Started {formatDate(workflow.created_at)}</span>
              {workflow.completed_at && (
                <span>
                  Completed {formatDate(workflow.completed_at)}
                </span>
              )}
              <span>
                {workflow.completed_steps}/{workflow.total_steps} steps
              </span>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {/* View mode toggle */}
            <div className="flex items-center rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]">
              <button
                onClick={() => setViewMode("pipeline")}
                className={cn(
                  "flex items-center gap-1 px-3 py-1.5 text-xs font-medium transition-colors",
                  viewMode === "pipeline"
                    ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                    : "text-[var(--dgr-text-secondary)]"
                )}
              >
                <List className="h-3.5 w-3.5" />
                Pipeline
              </button>
              <button
                onClick={() => setViewMode("dag")}
                className={cn(
                  "flex items-center gap-1 border-l border-[var(--dgr-border)] px-3 py-1.5 text-xs font-medium transition-colors",
                  viewMode === "dag"
                    ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                    : "text-[var(--dgr-text-secondary)]"
                )}
              >
                <GitBranch className="h-3.5 w-3.5" />
                DAG View
              </button>
            </div>

            {workflow.status === "paused" && (
              <button
                onClick={() =>
                  resumeWorkflow.mutate({
                    approved: true,
                  })
                }
                disabled={resumeWorkflow.isPending}
                className="flex items-center gap-2 rounded-lg bg-green-600 px-4 py-2 text-sm font-medium text-white hover:bg-green-700"
              >
                <Play className="h-4 w-4" />
                Resume
              </button>
            )}
            {workflow.status === "running" && (
              <button
                onClick={() => cancelWorkflow.mutate(workflow.id)}
                disabled={cancelWorkflow.isPending}
                className="flex items-center gap-2 rounded-lg border border-red-300 px-4 py-2 text-sm font-medium text-red-600 hover:bg-red-50 dark:border-red-800 dark:text-red-400 dark:hover:bg-red-900/20"
              >
                <XCircle className="h-4 w-4" />
                Cancel
              </button>
            )}
          </div>
        </div>
      </div>

      {/* DAG View */}
      {viewMode === "dag" ? (
        <WorkflowPanel workflowId={workflowId} />
      ) : (
        /* Pipeline View (original) */
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Left: Progress */}
          <div className="lg:col-span-1">
            <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
              <h2 className="mb-4 text-sm font-semibold text-[var(--dgr-text)]">
                Agent Pipeline
              </h2>
              <WorkflowProgress
                tasks={workflow.agent_tasks}
                currentAgent={workflow.current_agent}
                progressPercent={workflow.progress_percent}
              />
            </div>
          </div>

          {/* Right: Results */}
          <div className="lg:col-span-2 space-y-6">
            {/* Error message */}
            {workflow.error_message && (
              <div className="rounded-xl border border-red-200 bg-red-50 p-5 dark:border-red-800 dark:bg-red-900/20">
                <h3 className="text-sm font-semibold text-red-700 dark:text-red-400">
                  Error
                </h3>
                <p className="mt-1 text-sm text-red-600 dark:text-red-300">
                  {workflow.error_message}
                </p>
              </div>
            )}

            {/* Results */}
            {workflow.result && (
              <>
                {/* Summary */}
                <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
                  <h2 className="text-sm font-semibold text-[var(--dgr-text)]">
                    Summary
                  </h2>
                  <p className="mt-2 text-sm leading-relaxed text-[var(--dgr-text)]">
                    {workflow.result.summary}
                  </p>
                  {workflow.result.confidence_score > 0 && (
                    <div className="mt-3 flex items-center gap-2">
                      <span className="text-xs text-[var(--dgr-text-secondary)]">
                        Confidence:
                      </span>
                      <div className="h-2 w-24 overflow-hidden rounded-full bg-surface-200 dark:bg-surface-700">
                        <div
                          className={cn(
                            "h-full rounded-full",
                            workflow.result.confidence_score >= 0.8
                              ? "bg-green-500"
                              : workflow.result.confidence_score >= 0.5
                                ? "bg-yellow-500"
                                : "bg-red-500"
                          )}
                          style={{
                            width: `${workflow.result.confidence_score * 100}%`,
                          }}
                        />
                      </div>
                      <span className="text-xs font-medium text-[var(--dgr-text)]">
                        {(workflow.result.confidence_score * 100).toFixed(0)}%
                      </span>
                    </div>
                  )}
                </div>

                {/* Key Findings */}
                {workflow.result.key_findings.length > 0 && (
                  <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
                    <h2 className="text-sm font-semibold text-[var(--dgr-text)]">
                      Key Findings
                    </h2>
                    <ul className="mt-3 space-y-2">
                      {workflow.result.key_findings.map((finding, idx) => (
                        <li key={idx} className="flex gap-2 text-sm">
                          <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-primary-100 text-[10px] font-bold text-primary-700 dark:bg-primary-900/30 dark:text-primary-400">
                            {idx + 1}
                          </span>
                          <span className="text-[var(--dgr-text)]">
                            {finding}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Citations */}
                {workflow.result.citations.length > 0 && (
                  <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
                    <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--dgr-text)]">
                      <BookOpen className="h-4 w-4" />
                      Citations ({workflow.result.citations.length})
                    </h2>
                    <div className="mt-3 space-y-2">
                      {workflow.result.citations.map((cit, idx) => (
                        <div
                          key={idx}
                          className="rounded-md bg-surface-50 px-3 py-2 text-xs text-[var(--dgr-text)] dark:bg-surface-800/50"
                        >
                          <span className="font-medium text-[var(--dgr-text-secondary)]">
                            [{idx + 1}]
                          </span>{" "}
                          {(cit as Record<string, string>).title ||
                            (cit as Record<string, string>).text ||
                            JSON.stringify(cit)}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Report download */}
                {workflow.result.report_id && (
                  <div className="flex items-center gap-3">
                    <button
                      onClick={() =>
                        router.push(`/reports`)
                      }
                      className="flex items-center gap-2 rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white hover:bg-primary-600"
                    >
                      <Download className="h-4 w-4" />
                      View Report
                    </button>
                  </div>
                )}
              </>
            )}

            {/* Waiting state */}
            {!isTerminal && !workflow.result && (
              <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--dgr-border)] py-16">
                <Loader2 className="h-10 w-10 animate-spin text-accent-500" />
                <p className="mt-4 text-sm font-medium text-[var(--dgr-text)]">
                  Analysis in progress...
                </p>
                <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                  {workflow.current_agent
                    ? `Currently running: ${AGENT_LABELS[workflow.current_agent].label}`
                    : "Preparing workflow..."}
                </p>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
