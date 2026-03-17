import type { Citation } from "./chat.js";

/** The seven specialized AI agent types in the platform. */
export type AgentType =
  | "orchestrator"
  | "sequence-analysis"
  | "structure-prediction"
  | "pathway-analysis"
  | "literature-mining"
  | "variant-effect"
  | "report-generation";

/** Lifecycle status of an agent or workflow. */
export type AgentStatus =
  | "idle"
  | "planning"
  | "executing"
  | "synthesizing"
  | "complete"
  | "error";

/** A discrete task assigned to a single AI agent. */
export interface AgentTask {
  id: string;
  agentType: AgentType;
  status: AgentStatus;
  input: Record<string, unknown>;
  result: unknown | null;
  error: string | null;
  startedAt: string;
  completedAt?: string;
  parentTaskId?: string;
}

/** An end-to-end research workflow orchestrated across multiple agents. */
export interface ResearchWorkflow {
  id: string;
  projectId: string;
  question: string;
  plan: string[];
  agentTasks: AgentTask[];
  synthesis: string | null;
  citations: Citation[];
  status: AgentStatus;
  createdAt: string;
  updatedAt: string;
}

/** Status of a DAG node in the workflow visualization. */
export type NodeStatus = "pending" | "running" | "complete" | "error";

/** A node in the workflow DAG visualization. */
export interface DAGNode {
  id: string;
  label: string;
  agentType: AgentType;
  status: NodeStatus;
  durationMs: number | null;
  /** Topological depth level (0 = root). */
  depth: number;
  /** Horizontal position among siblings at the same depth. */
  lane: number;
}

/** An edge in the workflow DAG visualization. */
export interface DAGEdge {
  id: string;
  source: string;
  target: string;
  label?: string;
}

/** A single step in an agent's reasoning trace. */
export interface ReasoningStep {
  id: string;
  agentType: AgentType;
  action: string;
  toolName: string | null;
  toolArguments: Record<string, unknown> | null;
  toolResponse: unknown | null;
  intermediateResult: string | null;
  confidence: number;
  durationMs: number;
  timestamp: string;
}

/** SSE event for real-time workflow progress updates. */
export type WorkflowProgressEventType =
  | "node_started"
  | "node_completed"
  | "node_error"
  | "workflow_paused"
  | "workflow_completed"
  | "workflow_error"
  | "reasoning_step";

export interface WorkflowProgressEvent {
  type: WorkflowProgressEventType;
  workflowId: string;
  nodeId?: string;
  data: Record<string, unknown>;
  timestamp: string;
}
