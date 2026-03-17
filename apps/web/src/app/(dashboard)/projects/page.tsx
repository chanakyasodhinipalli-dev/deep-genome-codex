"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  FolderOpen,
  Plus,
  Database,
  Activity,
  Calendar,
  X,
} from "lucide-react";
import { useProjects, useCreateProject } from "@/lib/api/projects";
import { EmptyState } from "@/components/shared/EmptyState";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { cn, formatDate } from "@/lib/utils";

export default function ProjectsPage() {
  const router = useRouter();
  const { data: projects, isLoading } = useProjects();
  const createProject = useCreateProject();
  const [showNewModal, setShowNewModal] = useState(false);
  const [newName, setNewName] = useState("");
  const [newDescription, setNewDescription] = useState("");

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    try {
      const project = await createProject.mutateAsync({
        name: newName,
        description: newDescription,
      });
      setShowNewModal(false);
      setNewName("");
      setNewDescription("");
      router.push(`/projects/${project.id}`);
    } catch {
      // Error handled by react-query
    }
  };

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading projects..." />;
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
            Projects
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            Organize your research into projects.
          </p>
        </div>
        <button
          onClick={() => setShowNewModal(true)}
          className="flex items-center gap-2 rounded-lg bg-primary-700 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-primary-600"
        >
          <Plus className="h-4 w-4" />
          New Project
        </button>
      </div>

      {!projects || projects.length === 0 ? (
        <EmptyState
          icon={FolderOpen}
          title="No projects yet"
          description="Create your first project to organize datasets, analyses, and reports."
          action={{
            label: "Create Project",
            onClick: () => setShowNewModal(true),
          }}
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {projects.map((project) => (
            <button
              key={project.id}
              onClick={() => router.push(`/projects/${project.id}`)}
              className="flex flex-col rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5 text-left transition-all hover:border-primary-300 hover:shadow-md dark:hover:border-primary-700"
            >
              <div className="flex items-start justify-between">
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary-50 dark:bg-primary-900/30">
                  <FolderOpen className="h-5 w-5 text-primary-600 dark:text-primary-400" />
                </div>
                <span
                  className={cn(
                    "rounded-full px-2 py-0.5 text-xs font-medium",
                    project.status === "active"
                      ? "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400"
                      : "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400"
                  )}
                >
                  {project.status}
                </span>
              </div>
              <h3 className="mt-4 text-base font-semibold text-[var(--dgr-text)]">
                {project.name}
              </h3>
              <p className="mt-1 text-sm text-[var(--dgr-text-secondary)] line-clamp-2">
                {project.description}
              </p>
              <div className="mt-4 flex items-center gap-4 text-xs text-[var(--dgr-text-secondary)]">
                <span className="flex items-center gap-1">
                  <Database className="h-3.5 w-3.5" />
                  {project.datasetCount} datasets
                </span>
                <span className="flex items-center gap-1">
                  <Activity className="h-3.5 w-3.5" />
                  {project.analysisCount} analyses
                </span>
              </div>
              <div className="mt-3 flex items-center gap-1 text-xs text-[var(--dgr-text-secondary)]">
                <Calendar className="h-3.5 w-3.5" />
                Updated {formatDate(project.updatedAt)}
              </div>
            </button>
          ))}
        </div>
      )}

      {/* Create Modal */}
      {showNewModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 animate-fade-in">
          <div className="relative w-full max-w-md rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6 shadow-2xl animate-slide-up">
            <button
              onClick={() => setShowNewModal(false)}
              className="absolute right-4 top-4 rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 dark:hover:bg-surface-800"
            >
              <X className="h-5 w-5" />
            </button>
            <h2 className="text-lg font-semibold text-[var(--dgr-text)]">
              Create Project
            </h2>
            <form onSubmit={handleCreate} className="mt-4 space-y-4">
              <div>
                <label className="block text-sm font-medium text-[var(--dgr-text)]">
                  Name
                </label>
                <input
                  type="text"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  required
                  autoFocus
                  className="mt-1 w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                  placeholder="e.g., BRCA1 Variant Study"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-[var(--dgr-text)]">
                  Description
                </label>
                <textarea
                  value={newDescription}
                  onChange={(e) => setNewDescription(e.target.value)}
                  rows={3}
                  className="mt-1 w-full resize-none rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                  placeholder="Describe the research objective"
                />
              </div>
              <div className="flex justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setShowNewModal(false)}
                  className="rounded-lg border border-[var(--dgr-border)] px-4 py-2 text-sm font-medium text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createProject.isPending}
                  className="rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white hover:bg-primary-600 disabled:opacity-50"
                >
                  {createProject.isPending ? "Creating..." : "Create"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
