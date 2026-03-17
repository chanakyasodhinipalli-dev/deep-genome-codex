import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type WorkflowStatus =
  | "pending"
  | "running"
  | "paused"
  | "completed"
  | "failed"
  | "cancelled";

export type AgentType =
  | "research_orchestrator"
  | "sequence_analysis"
  | "structure_prediction"
  | "pathway_analysis"
  | "literature_mining"
  | "variant_effect"
  | "report_generation";

export type TaskStatus =
  | "pending"
  | "running"
  | "completed"
  | "failed"
  | "skipped";

export interface ToolCallRecord {
  tool_name: string;
  arguments: Record<string, unknown>;
  result_summary: string | null;
  duration_ms: number | null;
  success: boolean;
}

export interface AgentTaskStatus {
  task_id: string;
  agent_type: AgentType;
  status: TaskStatus;
  started_at: string | null;
  completed_at: string | null;
  input_summary: string | null;
  output_summary: string | null;
  error_message: string | null;
  tool_calls: ToolCallRecord[];
  duration_seconds: number | null;
}

export interface WorkflowResult {
  summary: string;
  key_findings: string[];
  confidence_score: number;
  citations: Record<string, unknown>[];
  data: Record<string, unknown>;
  report_id: string | null;
}

export interface Workflow {
  id: string;
  project_id: string;
  question: string;
  status: WorkflowStatus;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  agent_tasks: AgentTaskStatus[];
  current_agent: AgentType | null;
  progress_percent: number;
  result: WorkflowResult | null;
  error_message: string | null;
  total_steps: number;
  completed_steps: number;
}

export interface WorkflowSummary {
  id: string;
  project_id: string;
  question: string;
  status: WorkflowStatus;
  created_at: string;
  updated_at: string;
  progress_percent: number;
  current_agent: AgentType | null;
}

export interface CreateWorkflowRequest {
  project_id: string;
  question: string;
  agent_config?: {
    agents_to_use?: AgentType[];
    max_iterations?: number;
    auto_approve?: boolean;
    include_report?: boolean;
  };
  context?: Record<string, unknown>;
}

export interface ResumeWorkflowRequest {
  approved: boolean;
  feedback?: string;
  modified_input?: Record<string, unknown>;
}

export const AGENT_LABELS: Record<AgentType, { label: string; description: string }> = {
  research_orchestrator: { label: "Research Orchestrator", description: "Plans and coordinates the analysis" },
  sequence_analysis: { label: "Sequence Analysis", description: "BLAST search, similarity analysis, annotations" },
  structure_prediction: { label: "Structure Prediction", description: "ESMFold structure prediction with quality assessment" },
  pathway_analysis: { label: "Pathway Analysis", description: "KEGG/Reactome enrichment and interaction networks" },
  literature_mining: { label: "Literature Mining", description: "PubMed/bioRxiv search with citation extraction" },
  variant_effect: { label: "Variant Effect", description: "Pathogenicity prediction and population analysis" },
  report_generation: { label: "Report Generation", description: "Synthesize findings into a structured report" },
};

export function useWorkflows(projectId: string) {
  return useQuery({
    queryKey: ["workflows", projectId],
    queryFn: () =>
      apiClient.get<WorkflowSummary[]>(
        `/api/v1/agents/workflows?project_id=${projectId}`
      ),
    enabled: !!projectId,
    refetchInterval: 5000,
  });
}

export function useWorkflow(workflowId: string) {
  return useQuery({
    queryKey: ["workflow", workflowId],
    queryFn: () =>
      apiClient.get<Workflow>(`/api/v1/agents/workflows/${workflowId}`),
    enabled: !!workflowId,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return 5000;
      if (data.status === "running" || data.status === "pending") return 2000;
      return false;
    },
  });
}

export function useCreateWorkflow() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: CreateWorkflowRequest) =>
      apiClient.post<Workflow>("/api/v1/agents/workflows", data),
    onSuccess: (data) => {
      queryClient.invalidateQueries({
        queryKey: ["workflows", data.project_id],
      });
    },
  });
}

export function useCancelWorkflow() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (workflowId: string) =>
      apiClient.post<Workflow>(
        `/api/v1/agents/workflows/${workflowId}/cancel`
      ),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["workflow", data.id] });
      queryClient.invalidateQueries({
        queryKey: ["workflows", data.project_id],
      });
    },
  });
}

export function useResumeWorkflow(workflowId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: ResumeWorkflowRequest) =>
      apiClient.post<Workflow>(
        `/api/v1/agents/workflows/${workflowId}/resume`,
        data
      ),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["workflow", data.id] });
    },
  });
}

export function useApproveWorkflow(workflowId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (feedback?: string) =>
      apiClient.post<Workflow>(
        `/api/v1/agents/workflows/${workflowId}/resume`,
        { approved: true, feedback }
      ),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["workflow", data.id] });
    },
  });
}

export function useRejectWorkflow(workflowId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (feedback?: string) =>
      apiClient.post<Workflow>(
        `/api/v1/agents/workflows/${workflowId}/resume`,
        { approved: false, feedback }
      ),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["workflow", data.id] });
    },
  });
}

/** SSE event types for real-time workflow progress. */
export type WorkflowSSEEventType =
  | "node_started"
  | "node_completed"
  | "node_error"
  | "workflow_paused"
  | "workflow_completed"
  | "workflow_error"
  | "reasoning_step";

export interface WorkflowSSEEvent {
  type: WorkflowSSEEventType;
  workflowId: string;
  nodeId?: string;
  data: Record<string, unknown>;
  timestamp: string;
}

/**
 * Connect to a workflow's SSE stream for real-time progress updates.
 * Returns an AbortController to disconnect and a cleanup function.
 */
export function connectWorkflowStream(
  workflowId: string,
  onEvent: (event: WorkflowSSEEvent) => void,
  onError?: (error: Error) => void
): { abort: () => void } {
  const controller = new AbortController();

  (async () => {
    try {
      const BASE_URL =
        process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
      const tokenRes = await fetch("/api/auth/token", {
        credentials: "same-origin",
      });
      let authHeader = "";
      if (tokenRes.ok) {
        const tokenData = await tokenRes.json();
        if (tokenData.accessToken) {
          authHeader = tokenData.accessToken;
        }
      }

      const url = `${BASE_URL}/api/v1/agents/workflows/${workflowId}/stream`;
      const headers: Record<string, string> = {
        Accept: "text/event-stream",
        "X-Request-ID": crypto.randomUUID(),
      };
      if (authHeader) {
        headers["Authorization"] = `Bearer ${authHeader}`;
      }

      const response = await fetch(url, {
        method: "GET",
        headers,
        signal: controller.signal,
      });

      if (!response.ok) {
        throw new Error(`SSE connection failed: ${response.status}`);
      }

      const reader = response.body
        ?.pipeThrough(new TextDecoderStream())
        .getReader();

      if (!reader) {
        throw new Error("Response body is null");
      }

      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += value;
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";

        let currentEventType = "";
        let currentData = "";

        for (const line of lines) {
          if (line.startsWith("event:")) {
            currentEventType = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            currentData = line.slice(5).trim();
          } else if (line === "" && currentData) {
            try {
              const parsed = JSON.parse(currentData) as WorkflowSSEEvent;
              if (currentEventType) {
                parsed.type = currentEventType as WorkflowSSEEventType;
              }
              onEvent(parsed);
            } catch {
              // Skip malformed events
            }
            currentEventType = "";
            currentData = "";
          }
        }
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        onError?.(err as Error);
      }
    }
  })();

  return { abort: () => controller.abort() };
}
