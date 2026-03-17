"use client";

import { useState } from "react";
import { useParams } from "next/navigation";
import {
  FolderOpen,
  Database,
  Activity,
  FileBarChart,
  Settings,
  Calendar,
  Users,
} from "lucide-react";
import { useProject } from "@/lib/api/projects";
import { useDatasets } from "@/lib/api/datasets";
import { useWorkflows, AGENT_LABELS, type WorkflowSummary } from "@/lib/api/workflows";
import { LoadingScreen, Spinner } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";
import { DatasetTable } from "@/components/datasets/DatasetTable";
import { cn, formatDate } from "@/lib/utils";

type Tab = "overview" | "datasets" | "analyses" | "reports" | "settings";

const tabs: { id: Tab; label: string; icon: typeof FolderOpen }[] = [
  { id: "overview", label: "Overview", icon: FolderOpen },
  { id: "datasets", label: "Datasets", icon: Database },
  { id: "analyses", label: "Analyses", icon: Activity },
  { id: "reports", label: "Reports", icon: FileBarChart },
  { id: "settings", label: "Settings", icon: Settings },
];

export default function ProjectDetailPage() {
  const params = useParams();
  const projectId = params.id as string;
  const { data: project, isLoading } = useProject(projectId);
  const { data: datasets } = useDatasets(projectId);
  const { data: workflows } = useWorkflows(projectId);
  const [activeTab, setActiveTab] = useState<Tab>("overview");

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading project..." />;
  }

  if (!project) {
    return (
      <EmptyState
        icon={FolderOpen}
        title="Project not found"
        description="The project you are looking for does not exist or you do not have access."
      />
    );
  }

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div>
        <div className="flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-primary-50 dark:bg-primary-900/30">
            <FolderOpen className="h-6 w-6 text-primary-600 dark:text-primary-400" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
              {project.name}
            </h1>
            <p className="text-sm text-[var(--dgr-text-secondary)]">
              {project.description}
            </p>
          </div>
        </div>
        <div className="mt-4 flex items-center gap-6 text-sm text-[var(--dgr-text-secondary)]">
          <span className="flex items-center gap-1.5">
            <Database className="h-4 w-4" />
            {project.datasetCount} datasets
          </span>
          <span className="flex items-center gap-1.5">
            <Activity className="h-4 w-4" />
            {project.analysisCount} analyses
          </span>
          <span className="flex items-center gap-1.5">
            <Calendar className="h-4 w-4" />
            Created {formatDate(project.createdAt)}
          </span>
          <span className="flex items-center gap-1.5">
            <Users className="h-4 w-4" />
            {project.owner.name}
          </span>
        </div>
      </div>

      {/* Tabs */}
      <div className="border-b border-[var(--dgr-border)]">
        <div className="flex gap-0">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={cn(
                "flex items-center gap-2 border-b-2 px-5 py-3 text-sm font-medium transition-colors",
                activeTab === tab.id
                  ? "border-primary-600 text-primary-700 dark:text-primary-400"
                  : "border-transparent text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
              )}
            >
              <tab.icon className="h-4 w-4" />
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Tab Content */}
      {activeTab === "overview" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
            <h3 className="text-sm font-semibold text-[var(--dgr-text)]">
              Project Details
            </h3>
            <div className="mt-4 space-y-3">
              <div className="flex justify-between">
                <span className="text-sm text-[var(--dgr-text-secondary)]">
                  Status
                </span>
                <span className="rounded-full bg-green-100 px-2 py-0.5 text-xs font-medium text-green-700 capitalize dark:bg-green-900/30 dark:text-green-400">
                  {project.status}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-sm text-[var(--dgr-text-secondary)]">
                  Created
                </span>
                <span className="text-sm text-[var(--dgr-text)]">
                  {formatDate(project.createdAt)}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-sm text-[var(--dgr-text-secondary)]">
                  Last Updated
                </span>
                <span className="text-sm text-[var(--dgr-text)]">
                  {formatDate(project.updatedAt)}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-sm text-[var(--dgr-text-secondary)]">
                  Owner
                </span>
                <span className="text-sm text-[var(--dgr-text)]">
                  {project.owner.name}
                </span>
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
            <h3 className="text-sm font-semibold text-[var(--dgr-text)]">
              Summary
            </h3>
            <div className="mt-4 grid grid-cols-2 gap-4">
              <div className="rounded-lg bg-surface-50 p-4 text-center dark:bg-surface-800/50">
                <p className="text-2xl font-bold text-primary-700 dark:text-primary-400">
                  {project.datasetCount}
                </p>
                <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                  Datasets
                </p>
              </div>
              <div className="rounded-lg bg-surface-50 p-4 text-center dark:bg-surface-800/50">
                <p className="text-2xl font-bold text-accent-600 dark:text-accent-400">
                  {project.analysisCount}
                </p>
                <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                  Analyses
                </p>
              </div>
            </div>
          </div>
        </div>
      )}

      {activeTab === "datasets" && (
        <div>
          {datasets && datasets.length > 0 ? (
            <DatasetTable
              datasets={datasets}
              formatFilter=""
              statusFilter=""
            />
          ) : (
            <EmptyState
              icon={Database}
              title="No datasets in this project"
              description="Upload your first dataset to begin analysis."
            />
          )}
        </div>
      )}

      {activeTab === "analyses" && (
        <div>
          {workflows && workflows.length > 0 ? (
            <div className="space-y-3">
              {workflows.map((wf: WorkflowSummary) => (
                <a
                  key={wf.id}
                  href={`/analyses/${wf.id}`}
                  className="flex items-center gap-4 rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4 transition-colors hover:bg-surface-50 dark:hover:bg-surface-800/50"
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-[var(--dgr-text)]">
                      {wf.question}
                    </p>
                    <div className="mt-1 flex items-center gap-3 text-xs text-[var(--dgr-text-secondary)]">
                      <span>{formatDate(wf.created_at)}</span>
                      <span className="capitalize">{wf.status}</span>
                      {wf.current_agent && (
                        <span>{AGENT_LABELS[wf.current_agent].label}</span>
                      )}
                    </div>
                  </div>
                  {wf.status === "running" && (
                    <div className="h-1.5 w-20 overflow-hidden rounded-full bg-surface-200 dark:bg-surface-700">
                      <div
                        className="h-full rounded-full bg-accent-500"
                        style={{ width: `${wf.progress_percent}%` }}
                      />
                    </div>
                  )}
                </a>
              ))}
            </div>
          ) : (
            <EmptyState
              icon={Activity}
              title="No analyses yet"
              description="Run a sequence search, BLAST, or structure prediction to see results here."
            />
          )}
        </div>
      )}

      {activeTab === "reports" && (
        <EmptyState
          icon={FileBarChart}
          title="No reports generated"
          description="Complete an analysis workflow to generate a research report."
        />
      )}

      {activeTab === "settings" && (
        <div className="max-w-xl rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6">
          <h3 className="text-base font-semibold text-[var(--dgr-text)]">
            Project Settings
          </h3>
          <div className="mt-4 space-y-4">
            <div>
              <label className="block text-sm font-medium text-[var(--dgr-text)]">
                Name
              </label>
              <input
                type="text"
                defaultValue={project.name}
                className="mt-1 w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-[var(--dgr-text)]">
                Description
              </label>
              <textarea
                defaultValue={project.description}
                rows={3}
                className="mt-1 w-full resize-none rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div className="flex justify-between pt-2">
              <button className="rounded-lg border border-red-300 px-4 py-2 text-sm font-medium text-red-600 hover:bg-red-50 dark:border-red-800 dark:text-red-400 dark:hover:bg-red-900/20">
                Archive Project
              </button>
              <button className="rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white hover:bg-primary-600">
                Save Changes
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
