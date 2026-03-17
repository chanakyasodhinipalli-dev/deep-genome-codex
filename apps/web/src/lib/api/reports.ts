import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type ReportTemplate = "default" | "clinical" | "publication";
export type ReportExportFormat = "pdf" | "docx" | "markdown";
export type ReportStatus = "draft" | "generating" | "review" | "final";

export interface ReportFigure {
  id: string;
  type: "image" | "table" | "chart" | "structure";
  title: string;
  caption: string;
  data: string;
  sourceId?: string;
}

export interface ReportSection {
  id: string;
  title: string;
  content: string;
  order: number;
  figures: ReportFigure[];
}

export interface Report {
  id: string;
  projectId: string;
  workflowId: string | null;
  title: string;
  template: ReportTemplate;
  status: ReportStatus;
  sections: ReportSection[];
  markdownContent: string;
  createdAt: string;
  updatedAt: string;
  createdBy: string;
}

export interface ReportSummary {
  id: string;
  title: string;
  template: ReportTemplate;
  status: ReportStatus;
  createdAt: string;
  updatedAt: string;
}

export interface GenerateReportRequest {
  workflowId: string;
  template: ReportTemplate;
  title?: string;
  additionalInstructions?: string;
}

export interface UpdateReportRequest {
  title?: string;
  markdownContent?: string;
  sections?: ReportSection[];
  status?: ReportStatus;
}

export interface ExportReportResponse {
  downloadUrl: string;
  expiresAt: string;
}

export const TEMPLATE_INFO: Record<
  ReportTemplate,
  { label: string; description: string }
> = {
  default: {
    label: "Default",
    description: "Standard research report with methods, results, and discussion sections.",
  },
  clinical: {
    label: "Clinical",
    description: "Clinical-grade report following ACMG guidelines. Includes pathogenicity assessment and clinical significance.",
  },
  publication: {
    label: "Publication",
    description: "Manuscript-ready format with abstract, introduction, methods, results, discussion, and references.",
  },
};

export function useReports(projectId?: string) {
  return useQuery({
    queryKey: ["reports", projectId],
    queryFn: () => {
      const params = projectId ? `?project_id=${projectId}` : "";
      return apiClient.get<ReportSummary[]>(`/api/v1/reports${params}`);
    },
  });
}

export function useReport(reportId: string) {
  return useQuery({
    queryKey: ["report", reportId],
    queryFn: () => apiClient.get<Report>(`/api/v1/reports/${reportId}`),
    enabled: !!reportId,
  });
}

export function useGenerateReport() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: GenerateReportRequest) =>
      apiClient.post<Report>("/api/v1/reports/generate", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["reports"] });
    },
  });
}

export function useUpdateReport(reportId: string) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: UpdateReportRequest) =>
      apiClient.put<Report>(`/api/v1/reports/${reportId}`, data),
    onSuccess: (data) => {
      queryClient.setQueryData(["report", data.id], data);
      queryClient.invalidateQueries({ queryKey: ["reports"] });
    },
  });
}

export function useDeleteReport() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (reportId: string) =>
      apiClient.delete<void>(`/api/v1/reports/${reportId}`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["reports"] });
    },
  });
}

export function useExportReport() {
  return useMutation({
    mutationFn: (params: { reportId: string; format: ReportExportFormat }) =>
      apiClient.post<ExportReportResponse>(
        `/api/v1/reports/${params.reportId}/export`,
        { format: params.format }
      ),
  });
}
