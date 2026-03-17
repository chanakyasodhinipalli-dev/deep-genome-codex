"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  Plus,
  Clock,
  CheckCircle2,
  XCircle,
  Loader2,
  Pause,
  Search,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  useWorkflows,
  useCreateWorkflow,
  type WorkflowSummary,
  type WorkflowStatus,
  type AgentType,
  AGENT_LABELS,
} from "@/lib/api/workflows";
import { useProjects, type Project } from "@/lib/api/projects";
import { EmptyState } from "@/components/shared/EmptyState";
import { Spinner } from "@/components/shared/LoadingScreen";

const statusConfig: Record<
  WorkflowStatus,
  { icon: typeof Clock; color: string; label: string; bg: string }
> = {
  pending: {
    icon: Clock,
    color: "text-surface-500",
    label: "Pending",
    bg: "bg-surface-100 dark:bg-surface-800",
  },
  running: {
    icon: Loader2,
    color: "text-accent-500",
    label: "Running",
    bg: "bg-accent-100 dark:bg-accent-900/30",
  },
  paused: {
    icon: Pause,
    color: "text-yellow-500",
    label: "Paused",
    bg: "bg-yellow-100 dark:bg-yellow-900/30",
  },
  completed: {
    icon: CheckCircle2,
    color: "text-green-500",
    label: "Completed",
    bg: "bg-green-100 dark:bg-green-900/30",
  },
  failed: {
    icon: XCircle,
    color: "text-red-500",
    label: "Failed",
    bg: "bg-red-100 dark:bg-red-900/30",
  },
  cancelled: {
    icon: XCircle,
    color: "text-surface-400",
    label: "Cancelled",
    bg: "bg-surface-100 dark:bg-surface-800",
  },
};

export default function AnalysesPage() {
  const router = useRouter();
  const { data: projects } = useProjects();
  const [selectedProject, setSelectedProject] = useState<string>("");
  const [showCreateModal, setShowCreateModal] = useState(false);

  const projectId = selectedProject || projects?.[0]?.id || "";
  const { data: workflows, isLoading } = useWorkflows(projectId);

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
            Analyses
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            AI-powered research workflows with multi-agent orchestration.
          </p>
        </div>
        <div className="flex items-center gap-3">
          {projects && projects.length > 0 && (
            <select
              value={projectId}
              onChange={(e) => setSelectedProject(e.target.value)}
              className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none"
            >
              {projects.map((p: Project) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          )}
          <button
            onClick={() => setShowCreateModal(true)}
            className="flex items-center gap-2 rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-primary-600"
          >
            <Plus className="h-4 w-4" />
            New Analysis
          </button>
        </div>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center py-20">
          <Spinner className="h-8 w-8" />
        </div>
      ) : !workflows || workflows.length === 0 ? (
        <EmptyState
          icon={Activity}
          title="No analyses yet"
          description="Start a new AI-powered research workflow to analyze protein sequences, structures, and literature."
        />
      ) : (
        <div className="space-y-3">
          {workflows.map((wf: WorkflowSummary) => {
            const sc = statusConfig[wf.status];
            const StatusIcon = sc.icon;

            return (
              <button
                key={wf.id}
                onClick={() => router.push(`/analyses/${wf.id}`)}
                className="flex w-full items-center gap-4 rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5 text-left transition-colors hover:bg-surface-50 dark:hover:bg-surface-800/50"
              >
                <StatusIcon
                  className={cn(
                    "h-6 w-6 shrink-0",
                    sc.color,
                    wf.status === "running" && "animate-spin"
                  )}
                />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-[var(--dgr-text)]">
                    {wf.question}
                  </p>
                  <div className="mt-1 flex items-center gap-3 text-xs text-[var(--dgr-text-secondary)]">
                    <span>{formatDate(wf.created_at)}</span>
                    {wf.current_agent && (
                      <span>
                        Current: {AGENT_LABELS[wf.current_agent].label}
                      </span>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  {wf.status === "running" && (
                    <div className="w-24">
                      <div className="h-1.5 overflow-hidden rounded-full bg-surface-200 dark:bg-surface-700">
                        <div
                          className="h-full rounded-full bg-accent-500 transition-all"
                          style={{
                            width: `${wf.progress_percent}%`,
                          }}
                        />
                      </div>
                    </div>
                  )}
                  <span
                    className={cn(
                      "rounded-full px-2.5 py-1 text-xs font-medium",
                      sc.bg,
                      sc.color
                    )}
                  >
                    {sc.label}
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      )}

      {showCreateModal && (
        <CreateWorkflowModal
          projectId={projectId}
          onClose={() => setShowCreateModal(false)}
          onCreated={(id) => {
            setShowCreateModal(false);
            router.push(`/analyses/${id}`);
          }}
        />
      )}
    </div>
  );
}

function CreateWorkflowModal({
  projectId,
  onClose,
  onCreated,
}: {
  projectId: string;
  onClose: () => void;
  onCreated: (workflowId: string) => void;
}) {
  const [question, setQuestion] = useState("");
  const [selectedAgents, setSelectedAgents] = useState<AgentType[]>([
    "sequence_analysis",
    "literature_mining",
    "report_generation",
  ]);
  const createWorkflow = useCreateWorkflow();

  const allAgents: AgentType[] = [
    "sequence_analysis",
    "structure_prediction",
    "pathway_analysis",
    "literature_mining",
    "variant_effect",
    "report_generation",
  ];

  const toggleAgent = (agent: AgentType) => {
    setSelectedAgents((prev) =>
      prev.includes(agent)
        ? prev.filter((a) => a !== agent)
        : [...prev, agent]
    );
  };

  const handleSubmit = async () => {
    if (!question.trim() || question.length < 10) return;
    const result = await createWorkflow.mutateAsync({
      project_id: projectId,
      question,
      agent_config: {
        agents_to_use: selectedAgents,
        auto_approve: true,
        include_report: selectedAgents.includes("report_generation"),
      },
    });
    onCreated(result.id);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div className="mx-4 w-full max-w-lg rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] p-6 shadow-xl">
        <h2 className="text-lg font-semibold text-[var(--dgr-text)]">
          New Research Analysis
        </h2>
        <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
          Ask a research question and our AI agents will investigate it.
        </p>

        <div className="mt-5 space-y-4">
          <div>
            <label className="block text-sm font-medium text-[var(--dgr-text)]">
              Research Question
            </label>
            <textarea
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              rows={3}
              placeholder="e.g., Analyze the protein BRCA1 for structural domains, known mutations, and relevant literature..."
              className="mt-1 w-full resize-none rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-3 py-2 text-sm text-[var(--dgr-text)] placeholder:text-[var(--dgr-text-secondary)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-[var(--dgr-text)]">
              Agents to Use
            </label>
            <div className="mt-2 grid grid-cols-2 gap-2">
              {allAgents.map((agent) => (
                <button
                  key={agent}
                  onClick={() => toggleAgent(agent)}
                  className={cn(
                    "rounded-lg border px-3 py-2 text-left text-xs transition-colors",
                    selectedAgents.includes(agent)
                      ? "border-primary-500 bg-primary-50 text-primary-700 dark:bg-primary-900/20 dark:text-primary-400"
                      : "border-[var(--dgr-border)] text-[var(--dgr-text-secondary)] hover:bg-surface-50 dark:hover:bg-surface-800"
                  )}
                >
                  <span className="font-medium">
                    {AGENT_LABELS[agent].label}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="mt-6 flex justify-end gap-3">
          <button
            onClick={onClose}
            className="rounded-lg border border-[var(--dgr-border)] px-4 py-2 text-sm font-medium text-[var(--dgr-text)] hover:bg-surface-50 dark:hover:bg-surface-800"
          >
            Cancel
          </button>
          <button
            onClick={handleSubmit}
            disabled={question.length < 10 || createWorkflow.isPending}
            className="flex items-center gap-2 rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-primary-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {createWorkflow.isPending ? (
              <Spinner className="h-4 w-4" />
            ) : (
              <Search className="h-4 w-4" />
            )}
            Start Analysis
          </button>
        </div>
      </div>
    </div>
  );
}
