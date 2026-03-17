"use client";

import {
  CheckCircle2,
  Circle,
  Loader2,
  XCircle,
  SkipForward,
  ChevronDown,
  ChevronRight,
  Clock,
} from "lucide-react";
import { useState } from "react";
import { cn } from "@/lib/utils";
import {
  type AgentTaskStatus,
  type TaskStatus,
  type AgentType,
  AGENT_LABELS,
} from "@/lib/api/workflows";

interface WorkflowProgressProps {
  tasks: AgentTaskStatus[];
  currentAgent: AgentType | null;
  progressPercent: number;
  className?: string;
}

const statusConfig: Record<
  TaskStatus,
  { icon: typeof Circle; color: string; label: string }
> = {
  pending: {
    icon: Circle,
    color: "text-surface-400 dark:text-surface-500",
    label: "Pending",
  },
  running: {
    icon: Loader2,
    color: "text-accent-500",
    label: "Running",
  },
  completed: {
    icon: CheckCircle2,
    color: "text-green-500",
    label: "Completed",
  },
  failed: {
    icon: XCircle,
    color: "text-red-500",
    label: "Failed",
  },
  skipped: {
    icon: SkipForward,
    color: "text-surface-400",
    label: "Skipped",
  },
};

export function WorkflowProgress({
  tasks,
  currentAgent,
  progressPercent,
  className,
}: WorkflowProgressProps) {
  return (
    <div className={cn("space-y-4", className)}>
      {/* Overall progress bar */}
      <div className="space-y-2">
        <div className="flex items-center justify-between text-sm">
          <span className="font-medium text-[var(--dgr-text)]">
            Workflow Progress
          </span>
          <span className="text-[var(--dgr-text-secondary)]">
            {Math.round(progressPercent)}%
          </span>
        </div>
        <div className="h-2 overflow-hidden rounded-full bg-surface-200 dark:bg-surface-700">
          <div
            className="h-full rounded-full bg-accent-500 transition-all duration-500 ease-out"
            style={{ width: `${progressPercent}%` }}
          />
        </div>
      </div>

      {/* Agent task list */}
      <div className="space-y-1">
        {tasks.map((task) => (
          <WorkflowStepCard
            key={task.task_id}
            task={task}
            isCurrent={task.agent_type === currentAgent}
          />
        ))}
      </div>
    </div>
  );
}

function WorkflowStepCard({
  task,
  isCurrent,
}: {
  task: AgentTaskStatus;
  isCurrent: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const config = statusConfig[task.status];
  const StatusIcon = config.icon;
  const agentInfo = AGENT_LABELS[task.agent_type];

  return (
    <div
      className={cn(
        "rounded-lg border transition-colors",
        isCurrent
          ? "border-accent-300 bg-accent-50/50 dark:border-accent-700 dark:bg-accent-900/10"
          : "border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]"
      )}
    >
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex w-full items-center gap-3 px-4 py-3 text-left"
      >
        <StatusIcon
          className={cn(
            "h-5 w-5 shrink-0",
            config.color,
            task.status === "running" && "animate-spin"
          )}
        />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="text-sm font-medium text-[var(--dgr-text)]">
              {agentInfo.label}
            </span>
            <span
              className={cn(
                "rounded-full px-1.5 py-0.5 text-[10px] font-medium",
                task.status === "completed" &&
                  "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
                task.status === "running" &&
                  "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400",
                task.status === "failed" &&
                  "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
                task.status === "pending" &&
                  "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400",
                task.status === "skipped" &&
                  "bg-surface-100 text-surface-500 dark:bg-surface-800 dark:text-surface-400"
              )}
            >
              {config.label}
            </span>
          </div>
          <p className="mt-0.5 text-xs text-[var(--dgr-text-secondary)]">
            {task.output_summary || agentInfo.description}
          </p>
        </div>

        {task.duration_seconds != null && (
          <span className="flex items-center gap-1 text-xs text-[var(--dgr-text-secondary)]">
            <Clock className="h-3 w-3" />
            {task.duration_seconds.toFixed(1)}s
          </span>
        )}

        {(task.tool_calls.length > 0 || task.error_message) && (
          expanded ? (
            <ChevronDown className="h-4 w-4 shrink-0 text-[var(--dgr-text-secondary)]" />
          ) : (
            <ChevronRight className="h-4 w-4 shrink-0 text-[var(--dgr-text-secondary)]" />
          )
        )}
      </button>

      {expanded && (
        <div className="border-t border-[var(--dgr-border)] px-4 py-3 space-y-3">
          {task.error_message && (
            <div className="rounded-md bg-red-50 p-3 text-xs text-red-700 dark:bg-red-900/20 dark:text-red-300">
              {task.error_message}
            </div>
          )}

          {task.tool_calls.length > 0 && (
            <div className="space-y-2">
              <h4 className="text-xs font-medium text-[var(--dgr-text-secondary)]">
                Tool Calls ({task.tool_calls.length})
              </h4>
              {task.tool_calls.map((tc, idx) => (
                <div
                  key={idx}
                  className="flex items-center justify-between rounded-md bg-surface-50 px-3 py-2 dark:bg-surface-800/50"
                >
                  <div className="flex items-center gap-2">
                    {tc.success ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-green-500" />
                    ) : (
                      <XCircle className="h-3.5 w-3.5 text-red-500" />
                    )}
                    <span className="font-mono text-xs text-[var(--dgr-text)]">
                      {tc.tool_name}
                    </span>
                  </div>
                  {tc.duration_ms != null && (
                    <span className="text-[10px] text-[var(--dgr-text-secondary)]">
                      {tc.duration_ms.toFixed(0)}ms
                    </span>
                  )}
                </div>
              ))}
            </div>
          )}

          {task.input_summary && (
            <div>
              <h4 className="text-xs font-medium text-[var(--dgr-text-secondary)]">
                Input
              </h4>
              <p className="mt-1 text-xs text-[var(--dgr-text)]">
                {task.input_summary}
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
