"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import {
  CheckCircle2,
  XCircle,
  Loader2,
  Pause,
  ThumbsUp,
  ThumbsDown,
  MessageSquare,
} from "lucide-react";
import { cn } from "@/lib/utils";
import {
  useWorkflow,
  useApproveWorkflow,
  useRejectWorkflow,
  connectWorkflowStream,
  type WorkflowSSEEvent,
  AGENT_LABELS,
} from "@/lib/api/workflows";
import { AgentDAG, type DAGNode, type DAGEdge, type NodeStatus } from "./AgentDAG";
import { ReasoningTrace, type ReasoningStep } from "./ReasoningTrace";

interface WorkflowPanelProps {
  workflowId: string;
  className?: string;
}

function buildDAGFromWorkflow(
  workflow: NonNullable<ReturnType<typeof useWorkflow>["data"]>
): { nodes: DAGNode[]; edges: DAGEdge[] } {
  const tasks = workflow.agent_tasks;
  const nodes: DAGNode[] = [];
  const edges: DAGEdge[] = [];

  // Map agent task status to DAG node status
  const statusMap: Record<string, NodeStatus> = {
    pending: "pending",
    running: "running",
    completed: "complete",
    failed: "error",
    skipped: "pending",
  };

  // Assign depths: orchestrator at 0, others at 1, report at 2
  const depthMap: Record<string, number> = {
    research_orchestrator: 0,
    sequence_analysis: 1,
    structure_prediction: 1,
    pathway_analysis: 1,
    literature_mining: 1,
    variant_effect: 1,
    report_generation: 2,
  };

  // Track lanes per depth
  const laneCounters: Record<number, number> = {};

  for (const task of tasks) {
    const depth = depthMap[task.agent_type] ?? 1;
    const lane = laneCounters[depth] ?? 0;
    laneCounters[depth] = lane + 1;

    const agentInfo = AGENT_LABELS[task.agent_type];

    nodes.push({
      id: task.task_id,
      label: agentInfo?.label ?? task.agent_type,
      agentType: task.agent_type,
      status: statusMap[task.status] ?? "pending",
      durationMs: task.duration_seconds != null ? task.duration_seconds * 1000 : null,
      depth,
      lane,
    });
  }

  // Create edges: orchestrator -> all depth-1 tasks, all depth-1 tasks -> report
  const orchestratorTask = tasks.find(
    (t) => t.agent_type === "research_orchestrator"
  );
  const reportTask = tasks.find(
    (t) => t.agent_type === "report_generation"
  );
  const middleTasks = tasks.filter(
    (t) =>
      t.agent_type !== "research_orchestrator" &&
      t.agent_type !== "report_generation"
  );

  let edgeIdx = 0;
  if (orchestratorTask) {
    for (const mt of middleTasks) {
      edges.push({
        id: `edge-${edgeIdx++}`,
        source: orchestratorTask.task_id,
        target: mt.task_id,
      });
    }
  }
  if (reportTask) {
    for (const mt of middleTasks) {
      edges.push({
        id: `edge-${edgeIdx++}`,
        source: mt.task_id,
        target: reportTask.task_id,
      });
    }
  }

  return { nodes, edges };
}

export function WorkflowPanel({ workflowId, className }: WorkflowPanelProps) {
  const { data: workflow, isLoading } = useWorkflow(workflowId);
  const approveWorkflow = useApproveWorkflow(workflowId);
  const rejectWorkflow = useRejectWorkflow(workflowId);

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [reasoningSteps, setReasoningSteps] = useState<
    Map<string, ReasoningStep[]>
  >(new Map());
  const [feedback, setFeedback] = useState("");
  const [showFeedback, setShowFeedback] = useState(false);
  const streamRef = useRef<{ abort: () => void } | null>(null);

  // SSE connection for real-time updates
  useEffect(() => {
    if (!workflowId) return;
    if (
      workflow &&
      (workflow.status === "completed" ||
        workflow.status === "failed" ||
        workflow.status === "cancelled")
    ) {
      return;
    }

    const connection = connectWorkflowStream(
      workflowId,
      (event: WorkflowSSEEvent) => {
        if (event.type === "reasoning_step" && event.nodeId) {
          const step = event.data as unknown as ReasoningStep;
          setReasoningSteps((prev) => {
            const next = new Map(prev);
            const existing = next.get(event.nodeId!) ?? [];
            next.set(event.nodeId!, [...existing, step]);
            return next;
          });
        }
      },
      (error) => {
        console.error("Workflow SSE error:", error);
      }
    );

    streamRef.current = connection;

    return () => {
      connection.abort();
    };
  }, [workflowId, workflow?.status]);

  const handleNodeClick = useCallback((nodeId: string) => {
    setSelectedNodeId((prev) => (prev === nodeId ? null : nodeId));
  }, []);

  const handleApprove = useCallback(() => {
    approveWorkflow.mutate(feedback || undefined);
    setFeedback("");
    setShowFeedback(false);
  }, [approveWorkflow, feedback]);

  const handleReject = useCallback(() => {
    rejectWorkflow.mutate(feedback || undefined);
    setFeedback("");
    setShowFeedback(false);
  }, [rejectWorkflow, feedback]);

  if (isLoading || !workflow) {
    return (
      <div
        className={cn(
          "flex items-center justify-center py-20",
          className
        )}
      >
        <Loader2 className="h-8 w-8 animate-spin text-accent-500" />
      </div>
    );
  }

  const { nodes, edges } = buildDAGFromWorkflow(workflow);
  const completedCount = workflow.agent_tasks.filter(
    (t) => t.status === "completed"
  ).length;
  const totalCount = workflow.agent_tasks.length;
  const progressPercent = totalCount > 0 ? (completedCount / totalCount) * 100 : 0;

  const selectedTask = selectedNodeId
    ? workflow.agent_tasks.find((t) => t.task_id === selectedNodeId)
    : null;

  // Build reasoning steps from the selected task's tool calls
  const selectedTrace: ReasoningStep[] =
    reasoningSteps.get(selectedNodeId ?? "") ??
    (selectedTask
      ? selectedTask.tool_calls.map((tc, idx) => ({
          id: `${selectedNodeId}-tc-${idx}`,
          agentType: selectedTask.agent_type,
          action: tc.success ? "Tool execution" : "Tool execution (failed)",
          toolName: tc.tool_name,
          toolArguments: tc.arguments,
          toolResponse: tc.result_summary,
          intermediateResult: tc.result_summary,
          confidence: tc.success ? 0.85 : 0.2,
          durationMs: tc.duration_ms ?? 0,
          timestamp: selectedTask.started_at ?? new Date().toISOString(),
        }))
      : []);

  const selectedAgentType = selectedTask
    ? AGENT_LABELS[selectedTask.agent_type]?.label ?? selectedTask.agent_type
    : "";

  return (
    <div className={cn("space-y-6", className)}>
      {/* Question header */}
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
        <div className="flex items-center gap-2 text-xs text-[var(--dgr-text-secondary)]">
          <MessageSquare className="h-3.5 w-3.5" />
          Research Question
        </div>
        <p className="mt-2 text-sm font-medium text-[var(--dgr-text)]">
          {workflow.question}
        </p>
      </div>

      {/* Progress bar */}
      <div className="space-y-2">
        <div className="flex items-center justify-between text-sm">
          <span className="font-medium text-[var(--dgr-text)]">
            Overall Progress
          </span>
          <div className="flex items-center gap-2">
            {workflow.status === "running" && (
              <Loader2 className="h-3.5 w-3.5 animate-spin text-accent-500" />
            )}
            {workflow.status === "completed" && (
              <CheckCircle2 className="h-3.5 w-3.5 text-green-500" />
            )}
            {workflow.status === "failed" && (
              <XCircle className="h-3.5 w-3.5 text-red-500" />
            )}
            {workflow.status === "paused" && (
              <Pause className="h-3.5 w-3.5 text-yellow-500" />
            )}
            <span className="text-[var(--dgr-text-secondary)]">
              {completedCount}/{totalCount} agents ({Math.round(progressPercent)}
              %)
            </span>
          </div>
        </div>
        <div className="h-2 overflow-hidden rounded-full bg-surface-200 dark:bg-surface-700">
          <div
            className={cn(
              "h-full rounded-full transition-all duration-700 ease-out",
              workflow.status === "failed"
                ? "bg-red-500"
                : workflow.status === "paused"
                  ? "bg-yellow-500"
                  : "bg-accent-500"
            )}
            style={{ width: `${progressPercent}%` }}
          />
        </div>
      </div>

      {/* Human review controls */}
      {workflow.status === "paused" && (
        <div className="rounded-xl border border-yellow-200 bg-yellow-50 p-5 dark:border-yellow-800 dark:bg-yellow-900/20">
          <div className="flex items-center gap-2 text-sm font-semibold text-yellow-700 dark:text-yellow-400">
            <Pause className="h-4 w-4" />
            Awaiting Human Review
          </div>
          <p className="mt-2 text-xs text-yellow-600 dark:text-yellow-300">
            The workflow has paused for review. Please approve to continue or
            reject with feedback.
          </p>

          {showFeedback && (
            <textarea
              value={feedback}
              onChange={(e) => setFeedback(e.target.value)}
              placeholder="Optional feedback or instructions..."
              className="mt-3 w-full rounded-lg border border-yellow-300 bg-white px-3 py-2 text-sm text-[var(--dgr-text)] placeholder-surface-400 focus:border-yellow-500 focus:outline-none focus:ring-1 focus:ring-yellow-500 dark:border-yellow-700 dark:bg-surface-900"
              rows={2}
            />
          )}

          <div className="mt-3 flex items-center gap-2">
            <button
              onClick={handleApprove}
              disabled={approveWorkflow.isPending}
              className="flex items-center gap-1.5 rounded-lg bg-green-600 px-4 py-2 text-sm font-medium text-white hover:bg-green-700 disabled:opacity-50"
            >
              <ThumbsUp className="h-3.5 w-3.5" />
              Approve
            </button>
            <button
              onClick={handleReject}
              disabled={rejectWorkflow.isPending}
              className="flex items-center gap-1.5 rounded-lg border border-red-300 px-4 py-2 text-sm font-medium text-red-600 hover:bg-red-50 disabled:opacity-50 dark:border-red-800 dark:text-red-400 dark:hover:bg-red-900/20"
            >
              <ThumbsDown className="h-3.5 w-3.5" />
              Reject
            </button>
            {!showFeedback && (
              <button
                onClick={() => setShowFeedback(true)}
                className="text-xs text-yellow-600 hover:text-yellow-700 dark:text-yellow-400"
              >
                Add feedback
              </button>
            )}
          </div>
        </div>
      )}

      {/* DAG + Reasoning panel */}
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="lg:col-span-3">
          <AgentDAG
            nodes={nodes}
            edges={edges}
            onNodeClick={handleNodeClick}
            selectedNodeId={selectedNodeId ?? undefined}
          />
        </div>

        <div className="lg:col-span-2">
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
            {selectedNodeId && selectedTask ? (
              <ReasoningTrace
                trace={selectedTrace}
                agentType={selectedAgentType}
              />
            ) : (
              <div className="flex flex-col items-center justify-center py-12 text-center">
                <div className="rounded-2xl bg-surface-100 p-4 dark:bg-surface-800">
                  <MessageSquare className="h-8 w-8 text-surface-400" />
                </div>
                <p className="mt-4 text-sm font-medium text-[var(--dgr-text)]">
                  Select an agent node
                </p>
                <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                  Click a node in the DAG to view its reasoning trace
                </p>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Error message */}
      {workflow.error_message && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-5 dark:border-red-800 dark:bg-red-900/20">
          <div className="flex items-center gap-2 text-sm font-semibold text-red-700 dark:text-red-400">
            <XCircle className="h-4 w-4" />
            Workflow Error
          </div>
          <p className="mt-2 text-xs text-red-600 dark:text-red-300">
            {workflow.error_message}
          </p>
        </div>
      )}
    </div>
  );
}
