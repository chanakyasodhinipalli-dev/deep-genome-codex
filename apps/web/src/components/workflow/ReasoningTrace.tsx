"use client";

import { useState } from "react";
import {
  ChevronDown,
  ChevronRight,
  Clock,
  Wrench,
  Brain,
  CheckCircle2,
  AlertTriangle,
} from "lucide-react";
import { cn } from "@/lib/utils";

export interface ReasoningStep {
  id: string;
  agentType: string;
  action: string;
  toolName: string | null;
  toolArguments: Record<string, unknown> | null;
  toolResponse: unknown | null;
  intermediateResult: string | null;
  confidence: number;
  durationMs: number;
  timestamp: string;
}

interface ReasoningTraceProps {
  trace: ReasoningStep[];
  agentType: string;
  className?: string;
}

function ConfidenceBadge({ confidence }: { confidence: number }) {
  const level =
    confidence >= 0.8 ? "high" : confidence >= 0.5 ? "medium" : "low";
  const colors = {
    high: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
    medium:
      "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
    low: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold",
        colors[level]
      )}
    >
      {(confidence * 100).toFixed(0)}% {level}
    </span>
  );
}

function ToolCallDetail({
  toolName,
  toolArguments,
  toolResponse,
}: {
  toolName: string;
  toolArguments: Record<string, unknown> | null;
  toolResponse: unknown | null;
}) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="mt-2 rounded-md border border-[var(--dgr-border)] bg-surface-50 dark:bg-surface-800/50">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex w-full items-center gap-2 px-3 py-2 text-left text-xs"
      >
        {expanded ? (
          <ChevronDown className="h-3 w-3 shrink-0 text-[var(--dgr-text-secondary)]" />
        ) : (
          <ChevronRight className="h-3 w-3 shrink-0 text-[var(--dgr-text-secondary)]" />
        )}
        <Wrench className="h-3 w-3 shrink-0 text-accent-500" />
        <span className="font-mono font-medium text-[var(--dgr-text)]">
          {toolName}
        </span>
      </button>
      {expanded && (
        <div className="border-t border-[var(--dgr-border)] px-3 py-2 space-y-2">
          {toolArguments && Object.keys(toolArguments).length > 0 && (
            <div>
              <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--dgr-text-secondary)]">
                Arguments
              </span>
              <pre className="mt-1 overflow-x-auto rounded bg-surface-100 p-2 text-[10px] text-[var(--dgr-text)] dark:bg-surface-900">
                {JSON.stringify(toolArguments, null, 2)}
              </pre>
            </div>
          )}
          {toolResponse !== null && toolResponse !== undefined && (
            <div>
              <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--dgr-text-secondary)]">
                Response
              </span>
              <pre className="mt-1 max-h-48 overflow-auto rounded bg-surface-100 p-2 text-[10px] text-[var(--dgr-text)] dark:bg-surface-900">
                {typeof toolResponse === "string"
                  ? toolResponse
                  : JSON.stringify(toolResponse, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms}ms`;
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`;
  return `${(ms / 60000).toFixed(1)}m`;
}

export function ReasoningTrace({
  trace,
  agentType,
  className,
}: ReasoningTraceProps) {
  if (trace.length === 0) {
    return (
      <div
        className={cn(
          "flex flex-col items-center justify-center py-12 text-sm text-[var(--dgr-text-secondary)]",
          className
        )}
      >
        <Brain className="mb-2 h-8 w-8 opacity-40" />
        No reasoning trace available
      </div>
    );
  }

  const totalDuration = trace.reduce((sum, step) => sum + step.durationMs, 0);
  const toolCalls = trace.filter((s) => s.toolName).length;
  const avgConfidence =
    trace.reduce((sum, s) => sum + s.confidence, 0) / trace.length;

  return (
    <div className={cn("space-y-4", className)}>
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Brain className="h-4 w-4 text-accent-500" />
          <h3 className="text-sm font-semibold text-[var(--dgr-text)]">
            Reasoning Trace
          </h3>
          <span className="rounded bg-surface-100 px-1.5 py-0.5 text-[10px] font-medium text-[var(--dgr-text-secondary)] dark:bg-surface-800">
            {agentType}
          </span>
        </div>
        <ConfidenceBadge confidence={avgConfidence} />
      </div>

      {/* Summary stats */}
      <div className="flex gap-4 text-xs text-[var(--dgr-text-secondary)]">
        <span className="flex items-center gap-1">
          <Clock className="h-3 w-3" />
          {formatDuration(totalDuration)}
        </span>
        <span className="flex items-center gap-1">
          <Wrench className="h-3 w-3" />
          {toolCalls} tool call{toolCalls !== 1 ? "s" : ""}
        </span>
        <span>{trace.length} step{trace.length !== 1 ? "s" : ""}</span>
      </div>

      {/* Steps */}
      <div className="relative space-y-0">
        {/* Timeline line */}
        <div className="absolute left-[11px] top-3 bottom-3 w-px bg-[var(--dgr-border)]" />

        {trace.map((step, idx) => (
          <div key={step.id} className="relative pl-8 pb-4">
            {/* Timeline dot */}
            <div
              className={cn(
                "absolute left-[7px] top-1.5 h-[9px] w-[9px] rounded-full border-2",
                step.confidence >= 0.8
                  ? "border-green-500 bg-green-100 dark:bg-green-900/40"
                  : step.confidence >= 0.5
                    ? "border-yellow-500 bg-yellow-100 dark:bg-yellow-900/40"
                    : "border-red-500 bg-red-100 dark:bg-red-900/40"
              )}
            />

            {/* Step content */}
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium text-[var(--dgr-text)]">
                  {step.action}
                </span>
                <ConfidenceBadge confidence={step.confidence} />
                <span className="text-[10px] text-[var(--dgr-text-secondary)]">
                  {formatDuration(step.durationMs)}
                </span>
              </div>

              {step.intermediateResult && (
                <p className="mt-1 text-xs leading-relaxed text-[var(--dgr-text-secondary)]">
                  {step.intermediateResult}
                </p>
              )}

              {step.toolName && (
                <ToolCallDetail
                  toolName={step.toolName}
                  toolArguments={step.toolArguments}
                  toolResponse={step.toolResponse}
                />
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
