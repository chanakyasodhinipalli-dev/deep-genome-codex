"use client";

import { useState, useCallback, useEffect, useMemo } from "react";
import {
  FileText,
  Download,
  Eye,
  Edit3,
  Columns2,
  Wand2,
  Loader2,
  ChevronRight,
  GripVertical,
  Image,
  Table2,
  BarChart3,
  Box,
} from "lucide-react";
import { cn } from "@/lib/utils";
import {
  useUpdateReport,
  useExportReport,
  useGenerateReport,
  TEMPLATE_INFO,
  type ReportTemplate,
  type ReportExportFormat,
  type ReportSection,
} from "@/lib/api/reports";

interface ReportBuilderProps {
  reportId?: string;
  workflowId?: string;
  initialContent?: string;
  initialSections?: ReportSection[];
  initialTemplate?: ReportTemplate;
  initialTitle?: string;
  className?: string;
}

type ViewMode = "editor" | "preview" | "split";

function MarkdownPreview({ content }: { content: string }) {
  // Simple markdown rendering without external deps as a fallback.
  // When react-markdown is available, we use it; otherwise fall back to basic rendering.
  const [ReactMarkdownComponent, setReactMarkdownComponent] = useState<
    React.ComponentType<{ children: string; remarkPlugins?: unknown[] }> | null
  >(null);
  const [remarkGfmPlugin, setRemarkGfmPlugin] = useState<unknown>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      import("react-markdown"),
      import("remark-gfm"),
    ])
      .then(([mdMod, gfmMod]) => {
        if (!cancelled) {
          setReactMarkdownComponent(() => mdMod.default);
          setRemarkGfmPlugin(() => gfmMod.default);
        }
      })
      .catch(() => {
        // Fall back to basic rendering
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (ReactMarkdownComponent && remarkGfmPlugin) {
    return (
      <div className="prose prose-sm max-w-none text-[var(--dgr-text)] prose-headings:text-[var(--dgr-text)] prose-p:text-[var(--dgr-text)] prose-strong:text-[var(--dgr-text)] prose-a:text-accent-500 dark:prose-invert">
        <ReactMarkdownComponent remarkPlugins={[remarkGfmPlugin]}>
          {content}
        </ReactMarkdownComponent>
      </div>
    );
  }

  // Basic fallback: split by double newlines for paragraphs, handle headers
  const lines = content.split("\n");
  return (
    <div className="space-y-2 text-sm text-[var(--dgr-text)]">
      {lines.map((line, idx) => {
        if (line.startsWith("### ")) {
          return (
            <h3 key={idx} className="text-base font-bold mt-4">
              {line.slice(4)}
            </h3>
          );
        }
        if (line.startsWith("## ")) {
          return (
            <h2 key={idx} className="text-lg font-bold mt-4">
              {line.slice(3)}
            </h2>
          );
        }
        if (line.startsWith("# ")) {
          return (
            <h1 key={idx} className="text-xl font-bold mt-4">
              {line.slice(2)}
            </h1>
          );
        }
        if (line.startsWith("- ") || line.startsWith("* ")) {
          return (
            <li key={idx} className="ml-4 list-disc">
              {line.slice(2)}
            </li>
          );
        }
        if (line.trim() === "") return <div key={idx} className="h-2" />;
        return <p key={idx}>{line}</p>;
      })}
    </div>
  );
}

function SectionNav({
  sections,
  activeSection,
  onSectionClick,
}: {
  sections: ReportSection[];
  activeSection: string | null;
  onSectionClick: (sectionId: string) => void;
}) {
  return (
    <div className="space-y-0.5">
      <h4 className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-[var(--dgr-text-secondary)]">
        Sections
      </h4>
      {sections.map((section) => (
        <button
          key={section.id}
          onClick={() => onSectionClick(section.id)}
          className={cn(
            "flex w-full items-center gap-1.5 rounded-md px-2 py-1.5 text-left text-xs transition-colors",
            activeSection === section.id
              ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
              : "text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
          )}
        >
          <ChevronRight className="h-3 w-3 shrink-0" />
          <span className="truncate">{section.title}</span>
          {section.figures.length > 0 && (
            <span className="ml-auto shrink-0 rounded bg-surface-200 px-1 text-[9px] dark:bg-surface-700">
              {section.figures.length}
            </span>
          )}
        </button>
      ))}
    </div>
  );
}

const FIGURE_ICONS = {
  image: Image,
  table: Table2,
  chart: BarChart3,
  structure: Box,
};

export function ReportBuilder({
  reportId,
  workflowId,
  initialContent = "",
  initialSections = [],
  initialTemplate = "default",
  initialTitle = "Untitled Report",
  className,
}: ReportBuilderProps) {
  const [content, setContent] = useState(initialContent);
  const [title, setTitle] = useState(initialTitle);
  const [template, setTemplate] = useState<ReportTemplate>(initialTemplate);
  const [sections, setSections] = useState<ReportSection[]>(initialSections);
  const [viewMode, setViewMode] = useState<ViewMode>("split");
  const [activeSection, setActiveSection] = useState<string | null>(
    sections[0]?.id ?? null
  );
  const [isSaving, setIsSaving] = useState(false);
  const [showExportMenu, setShowExportMenu] = useState(false);

  const updateReport = useUpdateReport(reportId ?? "");
  const exportReport = useExportReport();
  const generateReport = useGenerateReport();

  // Sync content from sections
  useEffect(() => {
    if (initialContent) setContent(initialContent);
  }, [initialContent]);

  useEffect(() => {
    if (initialSections.length > 0) setSections(initialSections);
  }, [initialSections]);

  const handleSave = useCallback(async () => {
    if (!reportId) return;
    setIsSaving(true);
    try {
      await updateReport.mutateAsync({
        title,
        markdownContent: content,
        sections,
      });
    } finally {
      setIsSaving(false);
    }
  }, [reportId, title, content, sections, updateReport]);

  const handleExport = useCallback(
    async (format: ReportExportFormat) => {
      if (!reportId) return;
      setShowExportMenu(false);
      try {
        const result = await exportReport.mutateAsync({
          reportId,
          format,
        });
        window.open(result.downloadUrl, "_blank");
      } catch {
        // Error handled by mutation
      }
    },
    [reportId, exportReport]
  );

  const handleGenerateFullReport = useCallback(async () => {
    if (!workflowId) return;
    try {
      const result = await generateReport.mutateAsync({
        workflowId,
        template,
        title,
      });
      setContent(result.markdownContent);
      setSections(result.sections);
      if (result.sections.length > 0) {
        setActiveSection(result.sections[0].id);
      }
    } catch {
      // Error handled by mutation
    }
  }, [workflowId, template, title, generateReport]);

  const handleSectionClick = useCallback(
    (sectionId: string) => {
      setActiveSection(sectionId);
      // Scroll to section in editor
      const section = sections.find((s) => s.id === sectionId);
      if (section && content.includes(`## ${section.title}`)) {
        const textarea = document.getElementById(
          "report-editor"
        ) as HTMLTextAreaElement;
        if (textarea) {
          const idx = content.indexOf(`## ${section.title}`);
          textarea.setSelectionRange(idx, idx);
          textarea.focus();
        }
      }
    },
    [sections, content]
  );

  const handleDragFigure = useCallback(
    (e: React.DragEvent, figureMarkdown: string) => {
      e.dataTransfer.setData("text/plain", figureMarkdown);
    },
    []
  );

  const handleEditorDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      const data = e.dataTransfer.getData("text/plain");
      if (data) {
        const textarea = e.target as HTMLTextAreaElement;
        const pos = textarea.selectionStart;
        const before = content.slice(0, pos);
        const after = content.slice(pos);
        setContent(`${before}\n\n${data}\n\n${after}`);
      }
    },
    [content]
  );

  // Collect all figures from sections for the drag panel
  const allFigures = useMemo(
    () => sections.flatMap((s) => s.figures),
    [sections]
  );

  return (
    <div className={cn("flex h-full flex-col gap-4", className)}>
      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-3">
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className="min-w-0 flex-1 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm font-semibold text-[var(--dgr-text)] focus:border-accent-500 focus:outline-none focus:ring-1 focus:ring-accent-500"
          placeholder="Report title..."
        />

        {/* Template selector */}
        <select
          value={template}
          onChange={(e) => setTemplate(e.target.value as ReportTemplate)}
          className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-xs text-[var(--dgr-text)] focus:border-accent-500 focus:outline-none focus:ring-1 focus:ring-accent-500"
        >
          {(Object.entries(TEMPLATE_INFO) as [ReportTemplate, { label: string }][]).map(
            ([key, info]) => (
              <option key={key} value={key}>
                {info.label}
              </option>
            )
          )}
        </select>

        {/* View mode toggles */}
        <div className="flex items-center rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]">
          <button
            onClick={() => setViewMode("editor")}
            className={cn(
              "px-2.5 py-1.5 text-xs font-medium transition-colors",
              viewMode === "editor"
                ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                : "text-[var(--dgr-text-secondary)]"
            )}
            title="Editor only"
          >
            <Edit3 className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => setViewMode("split")}
            className={cn(
              "border-x border-[var(--dgr-border)] px-2.5 py-1.5 text-xs font-medium transition-colors",
              viewMode === "split"
                ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                : "text-[var(--dgr-text-secondary)]"
            )}
            title="Split view"
          >
            <Columns2 className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => setViewMode("preview")}
            className={cn(
              "px-2.5 py-1.5 text-xs font-medium transition-colors",
              viewMode === "preview"
                ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                : "text-[var(--dgr-text-secondary)]"
            )}
            title="Preview only"
          >
            <Eye className="h-3.5 w-3.5" />
          </button>
        </div>

        {/* Actions */}
        {workflowId && (
          <button
            onClick={handleGenerateFullReport}
            disabled={generateReport.isPending}
            className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-3 py-2 text-xs font-medium text-white hover:bg-accent-700 disabled:opacity-50"
          >
            {generateReport.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Wand2 className="h-3.5 w-3.5" />
            )}
            Generate Full Report
          </button>
        )}

        {reportId && (
          <>
            <button
              onClick={handleSave}
              disabled={isSaving}
              className="flex items-center gap-1.5 rounded-lg bg-primary-700 px-3 py-2 text-xs font-medium text-white hover:bg-primary-600 disabled:opacity-50"
            >
              {isSaving ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <FileText className="h-3.5 w-3.5" />
              )}
              Save
            </button>

            <div className="relative">
              <button
                onClick={() => setShowExportMenu(!showExportMenu)}
                className="flex items-center gap-1.5 rounded-lg border border-[var(--dgr-border)] px-3 py-2 text-xs font-medium text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
              >
                <Download className="h-3.5 w-3.5" />
                Export
              </button>
              {showExportMenu && (
                <div className="absolute right-0 top-full z-20 mt-1 w-36 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] py-1 shadow-lg">
                  {(["pdf", "docx", "markdown"] as ReportExportFormat[]).map(
                    (fmt) => (
                      <button
                        key={fmt}
                        onClick={() => handleExport(fmt)}
                        disabled={exportReport.isPending}
                        className="flex w-full items-center gap-2 px-3 py-2 text-xs text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
                      >
                        <Download className="h-3 w-3" />
                        {fmt.toUpperCase()}
                      </button>
                    )
                  )}
                </div>
              )}
            </div>
          </>
        )}
      </div>

      {/* Main content */}
      <div className="flex min-h-0 flex-1 gap-4">
        {/* Section navigation sidebar */}
        {sections.length > 0 && (
          <div className="hidden w-48 shrink-0 overflow-y-auto rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-3 lg:block">
            <SectionNav
              sections={sections}
              activeSection={activeSection}
              onSectionClick={handleSectionClick}
            />

            {/* Draggable figures */}
            {allFigures.length > 0 && (
              <div className="mt-4 space-y-1">
                <h4 className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-[var(--dgr-text-secondary)]">
                  Figures
                </h4>
                {allFigures.map((fig) => {
                  const FigIcon = FIGURE_ICONS[fig.type] ?? Image;
                  const markdown = `![${fig.title}](${fig.data})\n*${fig.caption}*`;
                  return (
                    <div
                      key={fig.id}
                      draggable
                      onDragStart={(e) => handleDragFigure(e, markdown)}
                      className="flex cursor-grab items-center gap-1.5 rounded-md px-2 py-1.5 text-xs text-[var(--dgr-text-secondary)] hover:bg-surface-100 active:cursor-grabbing dark:hover:bg-surface-800"
                    >
                      <GripVertical className="h-3 w-3 shrink-0 opacity-40" />
                      <FigIcon className="h-3 w-3 shrink-0" />
                      <span className="truncate">{fig.title}</span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* Editor + Preview */}
        <div className="flex min-h-0 flex-1 gap-4">
          {/* Editor */}
          {(viewMode === "editor" || viewMode === "split") && (
            <div
              className={cn(
                "min-h-0 flex-1",
                viewMode === "split" && "max-w-[50%]"
              )}
            >
              <textarea
                id="report-editor"
                value={content}
                onChange={(e) => setContent(e.target.value)}
                onDrop={handleEditorDrop}
                onDragOver={(e) => e.preventDefault()}
                placeholder="Start writing your report in Markdown..."
                className="h-full w-full resize-none rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-5 py-4 font-mono text-sm leading-relaxed text-[var(--dgr-text)] placeholder-surface-400 focus:border-accent-500 focus:outline-none focus:ring-1 focus:ring-accent-500"
                spellCheck
              />
            </div>
          )}

          {/* Preview */}
          {(viewMode === "preview" || viewMode === "split") && (
            <div
              className={cn(
                "min-h-0 flex-1 overflow-y-auto rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-6 py-5",
                viewMode === "split" && "max-w-[50%]"
              )}
            >
              {content ? (
                <MarkdownPreview content={content} />
              ) : (
                <div className="flex flex-col items-center justify-center py-20 text-center">
                  <FileText className="mb-3 h-10 w-10 text-surface-400" />
                  <p className="text-sm text-[var(--dgr-text-secondary)]">
                    Your report preview will appear here
                  </p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
