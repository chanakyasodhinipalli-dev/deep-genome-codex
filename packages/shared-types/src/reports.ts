/** Available report templates. */
export type ReportTemplate = "default" | "clinical" | "publication";

/** Export format for reports. */
export type ReportExportFormat = "pdf" | "docx" | "markdown";

/** Status of a report. */
export type ReportStatus = "draft" | "generating" | "review" | "final";

/** A section within a report. */
export interface ReportSection {
  id: string;
  title: string;
  content: string;
  order: number;
  /** Optional figures/tables referenced in this section. */
  figures: ReportFigure[];
}

/** A figure or table embedded in a report. */
export interface ReportFigure {
  id: string;
  type: "image" | "table" | "chart" | "structure";
  title: string;
  caption: string;
  /** URL or base64 data for the figure. */
  data: string;
  /** Source analysis/workflow that generated this figure. */
  sourceId?: string;
}

/** A full research report. */
export interface Report {
  id: string;
  projectId: string;
  workflowId: string | null;
  title: string;
  template: ReportTemplate;
  status: ReportStatus;
  sections: ReportSection[];
  /** Overall content in markdown format. */
  markdownContent: string;
  createdAt: string;
  updatedAt: string;
  createdBy: string;
}

/** Request payload for generating a report. */
export interface GenerateReportRequest {
  workflowId: string;
  template: ReportTemplate;
  title?: string;
  additionalInstructions?: string;
}

/** Request payload for exporting a report. */
export interface ExportReportRequest {
  reportId: string;
  format: ReportExportFormat;
}

/** Response from exporting a report. */
export interface ExportReportResponse {
  downloadUrl: string;
  expiresAt: string;
}
