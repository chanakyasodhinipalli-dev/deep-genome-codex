"use client";

import { useState, useCallback } from "react";
import {
  Workflow,
  Play,
  Loader2,
  AlertCircle,
  CheckCircle2,
  XCircle,
  Clock,
  Square,
  ChevronDown,
  ChevronRight,
  X,
  FileOutput,
  Cpu,
  HardDrive,
  Timer,
} from "lucide-react";
import { cn, formatDate, formatBytes } from "@/lib/utils";
import {
  usePipelines,
  usePipelineRuns,
  usePipelineRun,
  useSubmitPipeline,
  useCancelPipelineRun,
  type Pipeline,
  type PipelineRunStatus,
} from "@/lib/api/pipelines";
import { EmptyState } from "@/components/shared/EmptyState";
import { LoadingScreen } from "@/components/shared/LoadingScreen";

const STATUS_CONFIG: Record<
  PipelineRunStatus,
  { icon: typeof CheckCircle2; color: string; label: string }
> = {
  submitted: {
    icon: Clock,
    color: "text-blue-500",
    label: "Submitted",
  },
  queued: {
    icon: Clock,
    color: "text-yellow-500",
    label: "Queued",
  },
  running: {
    icon: Loader2,
    color: "text-accent-500",
    label: "Running",
  },
  succeeded: {
    icon: CheckCircle2,
    color: "text-green-500",
    label: "Succeeded",
  },
  failed: {
    icon: XCircle,
    color: "text-red-500",
    label: "Failed",
  },
  cancelled: {
    icon: Square,
    color: "text-surface-400",
    label: "Cancelled",
  },
};

function formatDuration(seconds: number | null): string {
  if (seconds === null) return "--";
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return `${h}h ${m}m`;
}

export default function PipelinesPage() {
  const { data: pipelines, isLoading: pipelinesLoading } = usePipelines();
  const { data: runs, isLoading: runsLoading } = usePipelineRuns();
  const submitPipeline = useSubmitPipeline();
  const cancelRun = useCancelPipelineRun();

  const [showSubmitForm, setShowSubmitForm] = useState(false);
  const [selectedPipelineId, setSelectedPipelineId] = useState("");
  const [pipelineParams, setPipelineParams] = useState<
    Record<string, string | number | boolean>
  >({});
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [expandedTasks, setExpandedTasks] = useState(false);

  const { data: selectedRun } = usePipelineRun(selectedRunId ?? "");

  const selectedPipeline = pipelines?.find((p) => p.id === selectedPipelineId);

  const handlePipelineSelect = useCallback(
    (pipeline: Pipeline) => {
      setSelectedPipelineId(pipeline.id);
      const defaults: Record<string, string | number | boolean> = {};
      for (const param of pipeline.parameters) {
        if (param.default !== undefined) {
          defaults[param.name] = param.default;
        }
      }
      setPipelineParams(defaults);
    },
    []
  );

  const handleSubmit = useCallback(() => {
    if (!selectedPipelineId) return;
    submitPipeline.mutate(
      {
        pipelineId: selectedPipelineId,
        parameters: pipelineParams,
      },
      {
        onSuccess: (result) => {
          setSelectedRunId(result.id);
          setShowSubmitForm(false);
          setSelectedPipelineId("");
          setPipelineParams({});
        },
      }
    );
  }, [selectedPipelineId, pipelineParams, submitPipeline]);

  const handleCancel = useCallback(
    (id: string) => {
      cancelRun.mutate(id);
    },
    [cancelRun]
  );

  if (pipelinesLoading || runsLoading) {
    return <LoadingScreen fullPage={false} message="Loading pipelines..." />;
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
            Pipelines
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            Run bioinformatics pipelines on your data.
          </p>
        </div>
        <button
          onClick={() => setShowSubmitForm(!showSubmitForm)}
          className="flex items-center gap-2 rounded-lg bg-primary-700 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-primary-600"
        >
          <Play className="h-4 w-4" />
          New Pipeline Run
        </button>
      </div>

      {showSubmitForm && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6 space-y-5 animate-fade-in">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[var(--dgr-text)]">
              Submit Pipeline Run
            </h2>
            <button
              onClick={() => setShowSubmitForm(false)}
              className="rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 dark:hover:bg-surface-800"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div>
            <label className="mb-2 block text-xs font-medium text-[var(--dgr-text)]">
              Select Pipeline
            </label>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {pipelines?.map((pipeline) => (
                <button
                  key={pipeline.id}
                  onClick={() => handlePipelineSelect(pipeline)}
                  className={cn(
                    "rounded-lg border p-4 text-left transition-colors",
                    selectedPipelineId === pipeline.id
                      ? "border-accent-500 bg-accent-50/50 ring-1 ring-accent-500 dark:bg-accent-900/10"
                      : "border-[var(--dgr-border)] hover:border-surface-300 dark:hover:border-surface-600"
                  )}
                >
                  <div className="flex items-center gap-2">
                    <Workflow className="h-4 w-4 text-primary-500" />
                    <span className="text-sm font-semibold text-[var(--dgr-text)]">
                      {pipeline.name}
                    </span>
                  </div>
                  <p className="mt-1.5 text-[10px] leading-relaxed text-[var(--dgr-text-secondary)]">
                    {pipeline.description}
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2 text-[10px]">
                    <span className="rounded-full bg-surface-100 px-2 py-0.5 text-[var(--dgr-text-secondary)] dark:bg-surface-800">
                      {pipeline.engine}
                    </span>
                    <span className="rounded-full bg-surface-100 px-2 py-0.5 text-[var(--dgr-text-secondary)] dark:bg-surface-800">
                      v{pipeline.version}
                    </span>
                    <span className="rounded-full bg-surface-100 px-2 py-0.5 text-[var(--dgr-text-secondary)] dark:bg-surface-800">
                      ~{pipeline.estimatedDuration}
                    </span>
                    {pipeline.gpuRequired && (
                      <span className="rounded-full bg-amber-100 px-2 py-0.5 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400">
                        GPU
                      </span>
                    )}
                  </div>
                </button>
              ))}
            </div>
            {(!pipelines || pipelines.length === 0) && (
              <p className="py-4 text-center text-xs text-[var(--dgr-text-secondary)]">
                No pipeline templates available.
              </p>
            )}
          </div>

          {selectedPipeline && selectedPipeline.parameters.length > 0 && (
            <div className="space-y-3">
              <label className="block text-xs font-medium text-[var(--dgr-text)]">
                Parameters
              </label>
              <div className="grid gap-3 sm:grid-cols-2">
                {selectedPipeline.parameters.map((param) => (
                  <div key={param.name}>
                    <label className="mb-1 block text-[10px] font-medium text-[var(--dgr-text)]">
                      {param.label}
                      {param.required && (
                        <span className="ml-1 text-red-500">*</span>
                      )}
                    </label>
                    {param.type === "select" ? (
                      <div className="relative">
                        <select
                          value={String(pipelineParams[param.name] ?? "")}
                          onChange={(e) =>
                            setPipelineParams((prev) => ({
                              ...prev,
                              [param.name]: e.target.value,
                            }))
                          }
                          className="w-full appearance-none rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 pr-8 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                        >
                          <option value="">Select...</option>
                          {param.options?.map((opt) => (
                            <option key={opt} value={opt}>
                              {opt}
                            </option>
                          ))}
                        </select>
                        <ChevronDown className="absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--dgr-text-secondary)] pointer-events-none" />
                      </div>
                    ) : param.type === "boolean" ? (
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={Boolean(pipelineParams[param.name])}
                          onChange={(e) =>
                            setPipelineParams((prev) => ({
                              ...prev,
                              [param.name]: e.target.checked,
                            }))
                          }
                          className="h-4 w-4 rounded border-[var(--dgr-border)] text-primary-600 focus:ring-primary-500"
                        />
                        <span className="text-xs text-[var(--dgr-text-secondary)]">
                          {param.description}
                        </span>
                      </label>
                    ) : (
                      <input
                        type={param.type === "number" ? "number" : "text"}
                        value={String(pipelineParams[param.name] ?? "")}
                        onChange={(e) =>
                          setPipelineParams((prev) => ({
                            ...prev,
                            [param.name]:
                              param.type === "number"
                                ? Number(e.target.value)
                                : e.target.value,
                          }))
                        }
                        placeholder={param.description}
                        className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                      />
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="flex items-center gap-3">
            <button
              onClick={handleSubmit}
              disabled={!selectedPipelineId || submitPipeline.isPending}
              className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
            >
              {submitPipeline.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Play className="h-4 w-4" />
              )}
              Submit Run
            </button>
            <button
              onClick={() => setShowSubmitForm(false)}
              className="rounded-lg px-4 py-2.5 text-sm font-medium text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
            >
              Cancel
            </button>
          </div>

          {submitPipeline.isError && (
            <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
              <AlertCircle className="h-4 w-4 shrink-0" />
              Failed to submit pipeline run. Please try again.
            </div>
          )}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Runs list */}
        <div className="lg:col-span-1">
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4">
            <h3 className="mb-3 text-xs font-semibold text-[var(--dgr-text)]">
              Pipeline Runs
            </h3>
            {!runs || runs.length === 0 ? (
              <EmptyState
                icon={Workflow}
                title="No runs yet"
                description="Submit a pipeline run to get started."
                className="py-8"
                action={{
                  label: "New Run",
                  onClick: () => setShowSubmitForm(true),
                }}
              />
            ) : (
              <div className="space-y-1.5 max-h-[600px] overflow-y-auto scrollbar-thin">
                {runs.map((run) => {
                  const statusCfg = STATUS_CONFIG[run.status];
                  const StatusIcon = statusCfg.icon;
                  return (
                    <button
                      key={run.id}
                      onClick={() => setSelectedRunId(run.id)}
                      className={cn(
                        "w-full flex items-center justify-between rounded-lg px-3 py-2.5 text-left text-xs transition-colors",
                        selectedRunId === run.id
                          ? "bg-accent-100 dark:bg-accent-900/30"
                          : "hover:bg-surface-100 dark:hover:bg-surface-800"
                      )}
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5">
                          <StatusIcon
                            className={cn(
                              "h-3.5 w-3.5 shrink-0",
                              statusCfg.color,
                              run.status === "running" && "animate-spin"
                            )}
                          />
                          <span className="truncate font-medium text-[var(--dgr-text)]">
                            {run.pipelineName}
                          </span>
                        </div>
                        <div className="mt-0.5 flex items-center gap-2 text-[10px] text-[var(--dgr-text-secondary)]">
                          <span>
                            {run.completedTasks}/{run.totalTasks} tasks
                          </span>
                          <span>{formatDate(run.submittedAt)}</span>
                        </div>
                      </div>
                      <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[var(--dgr-text-secondary)]" />
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Run detail */}
        <div className="lg:col-span-2">
          {selectedRun ? (
            <div className="space-y-4 animate-fade-in">
              <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
                <div className="flex items-center justify-between mb-4">
                  <div>
                    <h3 className="text-base font-semibold text-[var(--dgr-text)]">
                      {selectedRun.pipelineName}
                    </h3>
                    <p className="mt-0.5 text-xs text-[var(--dgr-text-secondary)]">
                      Run ID: {selectedRun.id}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {(() => {
                      const statusCfg = STATUS_CONFIG[selectedRun.status];
                      const StatusIcon = statusCfg.icon;
                      return (
                        <span
                          className={cn(
                            "flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium",
                            selectedRun.status === "succeeded" &&
                              "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
                            selectedRun.status === "failed" &&
                              "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
                            selectedRun.status === "running" &&
                              "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400",
                            (selectedRun.status === "submitted" ||
                              selectedRun.status === "queued") &&
                              "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
                            selectedRun.status === "cancelled" &&
                              "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400"
                          )}
                        >
                          <StatusIcon
                            className={cn(
                              "h-3.5 w-3.5",
                              selectedRun.status === "running" && "animate-spin"
                            )}
                          />
                          {statusCfg.label}
                        </span>
                      );
                    })()}
                    {(selectedRun.status === "running" ||
                      selectedRun.status === "submitted" ||
                      selectedRun.status === "queued") && (
                      <button
                        onClick={() => handleCancel(selectedRun.id)}
                        disabled={cancelRun.isPending}
                        className="flex items-center gap-1 rounded-lg border border-red-300 px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50 dark:border-red-700 dark:text-red-400 dark:hover:bg-red-900/20 disabled:opacity-50"
                      >
                        <Square className="h-3 w-3" />
                        Cancel
                      </button>
                    )}
                  </div>
                </div>

                {/* Stats */}
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="rounded-lg bg-[var(--dgr-bg)] p-3 border border-[var(--dgr-border)]">
                    <div className="flex items-center gap-1.5 text-[10px] text-[var(--dgr-text-secondary)]">
                      <Timer className="h-3 w-3" />
                      Duration
                    </div>
                    <p className="mt-1 text-sm font-semibold text-[var(--dgr-text)]">
                      {formatDuration(selectedRun.duration)}
                    </p>
                  </div>
                  <div className="rounded-lg bg-[var(--dgr-bg)] p-3 border border-[var(--dgr-border)]">
                    <div className="flex items-center gap-1.5 text-[10px] text-[var(--dgr-text-secondary)]">
                      <CheckCircle2 className="h-3 w-3" />
                      Tasks
                    </div>
                    <p className="mt-1 text-sm font-semibold text-[var(--dgr-text)]">
                      {selectedRun.completedTasks}/{selectedRun.totalTasks}
                      {selectedRun.failedTasks > 0 && (
                        <span className="ml-1 text-xs text-red-500">
                          ({selectedRun.failedTasks} failed)
                        </span>
                      )}
                    </p>
                  </div>
                  <div className="rounded-lg bg-[var(--dgr-bg)] p-3 border border-[var(--dgr-border)]">
                    <div className="flex items-center gap-1.5 text-[10px] text-[var(--dgr-text-secondary)]">
                      <Cpu className="h-3 w-3" />
                      CPU Hours
                    </div>
                    <p className="mt-1 text-sm font-semibold text-[var(--dgr-text)]">
                      {selectedRun.cpuHours?.toFixed(1) ?? "--"}
                    </p>
                  </div>
                  <div className="rounded-lg bg-[var(--dgr-bg)] p-3 border border-[var(--dgr-border)]">
                    <div className="flex items-center gap-1.5 text-[10px] text-[var(--dgr-text-secondary)]">
                      <HardDrive className="h-3 w-3" />
                      Peak Memory
                    </div>
                    <p className="mt-1 text-sm font-semibold text-[var(--dgr-text)]">
                      {selectedRun.peakMemoryGb
                        ? `${selectedRun.peakMemoryGb.toFixed(1)} GB`
                        : "--"}
                    </p>
                  </div>
                </div>

                {/* Progress bar */}
                {selectedRun.totalTasks > 0 && (
                  <div className="mt-4">
                    <div className="h-2 w-full rounded-full bg-surface-100 dark:bg-surface-800">
                      <div
                        className={cn(
                          "h-2 rounded-full transition-all",
                          selectedRun.status === "failed"
                            ? "bg-red-500"
                            : selectedRun.status === "succeeded"
                              ? "bg-green-500"
                              : "bg-accent-500"
                        )}
                        style={{
                          width: `${(selectedRun.completedTasks / selectedRun.totalTasks) * 100}%`,
                        }}
                      />
                    </div>
                  </div>
                )}

                {selectedRun.errorMessage && (
                  <div className="mt-4 flex items-start gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
                    <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                    <p>{selectedRun.errorMessage}</p>
                  </div>
                )}
              </div>

              {/* Tasks */}
              {selectedRun.tasks.length > 0 && (
                <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
                  <button
                    onClick={() => setExpandedTasks(!expandedTasks)}
                    className="flex w-full items-center justify-between"
                  >
                    <h3 className="text-xs font-semibold text-[var(--dgr-text)]">
                      Tasks ({selectedRun.tasks.length})
                    </h3>
                    {expandedTasks ? (
                      <ChevronDown className="h-4 w-4 text-[var(--dgr-text-secondary)]" />
                    ) : (
                      <ChevronRight className="h-4 w-4 text-[var(--dgr-text-secondary)]" />
                    )}
                  </button>
                  {expandedTasks && (
                    <div className="mt-3 space-y-1 animate-fade-in">
                      {selectedRun.tasks.map((task, idx) => {
                        const taskStatus =
                          STATUS_CONFIG[task.status] || STATUS_CONFIG.submitted;
                        const TaskIcon = taskStatus.icon;
                        return (
                          <div
                            key={idx}
                            className="flex items-center justify-between rounded-lg px-3 py-2 text-xs hover:bg-surface-100 dark:hover:bg-surface-800"
                          >
                            <div className="flex items-center gap-2">
                              <TaskIcon
                                className={cn(
                                  "h-3.5 w-3.5",
                                  taskStatus.color,
                                  task.status === "running" && "animate-spin"
                                )}
                              />
                              <span className="font-medium text-[var(--dgr-text)]">
                                {task.name}
                              </span>
                            </div>
                            <div className="flex items-center gap-3 text-[10px] text-[var(--dgr-text-secondary)]">
                              {task.cpuUsage !== null && (
                                <span>CPU: {task.cpuUsage.toFixed(0)}%</span>
                              )}
                              {task.memoryUsageMb !== null && (
                                <span>
                                  Mem: {(task.memoryUsageMb / 1024).toFixed(1)}{" "}
                                  GB
                                </span>
                              )}
                              {task.exitCode !== null && (
                                <span
                                  className={
                                    task.exitCode === 0
                                      ? "text-green-500"
                                      : "text-red-500"
                                  }
                                >
                                  Exit: {task.exitCode}
                                </span>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}

              {/* Outputs */}
              {selectedRun.outputs.length > 0 && (
                <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
                  <h3 className="mb-3 text-xs font-semibold text-[var(--dgr-text)]">
                    Output Files ({selectedRun.outputs.length})
                  </h3>
                  <div className="space-y-1">
                    {selectedRun.outputs.map((output, idx) => (
                      <div
                        key={idx}
                        className="flex items-center justify-between rounded-lg px-3 py-2 text-xs hover:bg-surface-100 dark:hover:bg-surface-800"
                      >
                        <div className="flex items-center gap-2">
                          <FileOutput className="h-3.5 w-3.5 text-primary-500" />
                          <span className="font-medium text-[var(--dgr-text)]">
                            {output.name}
                          </span>
                        </div>
                        <div className="flex items-center gap-3 text-[10px] text-[var(--dgr-text-secondary)]">
                          <span>{output.type}</span>
                          <span>{formatBytes(output.size)}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <EmptyState
              icon={Workflow}
              title="No run selected"
              description="Submit a new pipeline run or select one from the list to view details."
              action={
                !showSubmitForm
                  ? {
                      label: "New Run",
                      onClick: () => setShowSubmitForm(true),
                    }
                  : undefined
              }
            />
          )}
        </div>
      </div>
    </div>
  );
}
