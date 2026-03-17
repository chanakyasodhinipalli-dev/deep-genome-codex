"use client";

import { useState, useCallback } from "react";
import {
  Microscope,
  Loader2,
  AlertCircle,
  CheckCircle2,
  Upload,
  Play,
  Settings2,
  BarChart3,
  Table2,
  ArrowLeft,
  Dna,
  GitFork,
  Network,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";

type AnalysisStatus = "created" | "running" | "completed" | "failed";

interface ScRNADataset {
  id: string;
  name: string;
  description: string;
  fileUrl: string;
  cellCount: number;
  geneCount: number;
  format: "h5ad" | "10x_mtx" | "loom";
  species: string;
  tissue: string;
  uploadedAt: string;
}

interface ScRNAAnalysis {
  id: string;
  datasetId: string;
  datasetName: string;
  status: AnalysisStatus;
  config: {
    minGenes: number;
    maxGenes: number;
    minCells: number;
    maxMitoPercent: number;
    nPcs: number;
    resolution: number;
    annotationMethod: "celltypist" | "sctype" | "manual";
    nNeighbors: number;
  };
  qcMetrics: {
    totalCellsBefore: number;
    totalCellsAfter: number;
    medianGenesPerCell: number;
    medianUMIsPerCell: number;
    medianMitoPercent: number;
    doubletRate: number;
  } | null;
  clusters: {
    clusterId: number;
    cellCount: number;
    cellType: string;
    markerGenes: string[];
    confidenceScore: number;
  }[] | null;
  differentialExpression: {
    gene: string;
    cluster: number;
    logFoldChange: number;
    pValue: number;
    adjustedPValue: number;
    percentExpressed: number;
  }[] | null;
  trajectoryAvailable: boolean;
  grnAvailable: boolean;
  umapCoordinatesUrl: string | null;
  createdAt: string;
  completedAt: string | null;
}

function useScRNADatasets() {
  return useQuery({
    queryKey: ["scrna-datasets"],
    queryFn: () => apiClient.get<ScRNADataset[]>("/api/v1/scrna-seq/datasets"),
  });
}

function useScRNAAnalyses(datasetId: string | undefined) {
  return useQuery({
    queryKey: ["scrna-analyses", datasetId],
    queryFn: () =>
      apiClient.get<ScRNAAnalysis[]>(
        `/api/v1/scrna-seq/analyses?dataset_id=${datasetId}`
      ),
    enabled: !!datasetId,
  });
}

function useScRNAAnalysis(analysisId: string | undefined) {
  return useQuery({
    queryKey: ["scrna-analysis", analysisId],
    queryFn: () =>
      apiClient.get<ScRNAAnalysis>(`/api/v1/scrna-seq/analyses/${analysisId}`),
    enabled: !!analysisId,
    refetchInterval: 10000,
  });
}

function useRunScRNAAnalysis() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: {
      datasetId: string;
      config: ScRNAAnalysis["config"];
    }) => apiClient.post<ScRNAAnalysis>("/api/v1/scrna-seq/analyses", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["scrna-analyses"] });
    },
  });
}

const STATUS_COLORS: Record<AnalysisStatus, string> = {
  created: "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400",
  running: "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400",
  completed: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
  failed: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
};

type ViewMode = "datasets" | "config" | "results";

export default function ScRNASeqPage() {
  const [view, setView] = useState<ViewMode>("datasets");
  const [selectedDatasetId, setSelectedDatasetId] = useState<string | null>(null);
  const [selectedAnalysisId, setSelectedAnalysisId] = useState<string | null>(null);

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          {view !== "datasets" && (
            <button
              onClick={() => {
                setView("datasets");
                setSelectedAnalysisId(null);
              }}
              className="flex items-center gap-1 text-xs text-accent-500 hover:text-accent-400 mb-2"
            >
              <ArrowLeft className="h-3 w-3" />
              Back
            </button>
          )}
          <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
            Single-cell RNA-seq Analysis
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            Analyze single-cell transcriptomics data with automated QC,
            clustering, annotation, and trajectory inference.
          </p>
        </div>
      </div>

      {view === "datasets" && (
        <DatasetSelection
          selectedId={selectedDatasetId}
          onSelect={(id) => setSelectedDatasetId(id)}
          onConfigure={() => setView("config")}
          onViewResults={(analysisId) => {
            setSelectedAnalysisId(analysisId);
            setView("results");
          }}
        />
      )}
      {view === "config" && selectedDatasetId && (
        <AnalysisConfiguration
          datasetId={selectedDatasetId}
          onComplete={(analysisId) => {
            setSelectedAnalysisId(analysisId);
            setView("results");
          }}
        />
      )}
      {view === "results" && selectedAnalysisId && (
        <AnalysisResults analysisId={selectedAnalysisId} />
      )}
    </div>
  );
}

function DatasetSelection({
  selectedId,
  onSelect,
  onConfigure,
  onViewResults,
}: {
  selectedId: string | null;
  onSelect: (id: string) => void;
  onConfigure: () => void;
  onViewResults: (id: string) => void;
}) {
  const { data: datasets, isLoading } = useScRNADatasets();
  const { data: analyses } = useScRNAAnalyses(selectedId || undefined);

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading datasets..." />;
  }

  if (!datasets || datasets.length === 0) {
    return (
      <EmptyState
        icon={Microscope}
        title="No scRNA-seq datasets"
        description="Upload a single-cell RNA-seq dataset to begin analysis."
      />
    );
  }

  return (
    <div className="space-y-4">
      {/* Dataset cards */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {datasets.map((ds) => (
          <button
            key={ds.id}
            onClick={() => onSelect(ds.id)}
            className={cn(
              "rounded-xl border bg-[var(--dgr-bg-secondary)] p-4 text-left transition-colors",
              ds.id === selectedId
                ? "border-accent-500"
                : "border-[var(--dgr-border)] hover:border-accent-500/50"
            )}
          >
            <h4 className="text-sm font-semibold text-[var(--dgr-text)]">
              {ds.name}
            </h4>
            <p className="text-[10px] text-[var(--dgr-text-secondary)] mt-0.5">
              {ds.description}
            </p>
            <div className="mt-2 grid grid-cols-2 gap-2 text-[10px]">
              <div>
                <span className="text-[var(--dgr-text-secondary)]">Cells:</span>{" "}
                <span className="text-[var(--dgr-text)] font-medium">
                  {ds.cellCount.toLocaleString()}
                </span>
              </div>
              <div>
                <span className="text-[var(--dgr-text-secondary)]">Genes:</span>{" "}
                <span className="text-[var(--dgr-text)] font-medium">
                  {ds.geneCount.toLocaleString()}
                </span>
              </div>
              <div>
                <span className="text-[var(--dgr-text-secondary)]">
                  Species:
                </span>{" "}
                <span className="text-[var(--dgr-text)]">{ds.species}</span>
              </div>
              <div>
                <span className="text-[var(--dgr-text-secondary)]">
                  Tissue:
                </span>{" "}
                <span className="text-[var(--dgr-text)]">{ds.tissue}</span>
              </div>
            </div>
            <div className="mt-2 flex items-center justify-between">
              <span className="rounded bg-surface-100 px-1.5 py-0.5 text-[9px] text-[var(--dgr-text-secondary)] dark:bg-surface-800">
                {ds.format}
              </span>
              <span className="text-[9px] text-[var(--dgr-text-secondary)]">
                {formatDate(ds.uploadedAt)}
              </span>
            </div>
          </button>
        ))}
      </div>

      {selectedId && (
        <div className="flex items-center gap-3">
          <button
            onClick={onConfigure}
            className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-4 py-2 text-sm font-medium text-white hover:bg-accent-700"
          >
            <Play className="h-4 w-4" />
            New Analysis
          </button>
        </div>
      )}

      {/* Previous analyses */}
      {analyses && analyses.length > 0 && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-3">
            Previous Analyses
          </h3>
          <div className="space-y-2">
            {analyses.map((a) => (
              <button
                key={a.id}
                onClick={() => onViewResults(a.id)}
                className="w-full flex items-center justify-between rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] p-3 text-left hover:border-accent-500/50 transition-colors"
              >
                <div>
                  <p className="text-xs font-medium text-[var(--dgr-text)]">
                    Analysis {a.id.slice(0, 8)}
                  </p>
                  <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                    Resolution: {a.config.resolution} | {a.config.annotationMethod} |{" "}
                    {formatDate(a.createdAt)}
                  </p>
                </div>
                <span
                  className={cn(
                    "rounded-full px-2 py-0.5 text-[10px] font-medium capitalize",
                    STATUS_COLORS[a.status]
                  )}
                >
                  {a.status}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function AnalysisConfiguration({
  datasetId,
  onComplete,
}: {
  datasetId: string;
  onComplete: (analysisId: string) => void;
}) {
  const runAnalysis = useRunScRNAAnalysis();
  const [minGenes, setMinGenes] = useState(200);
  const [maxGenes, setMaxGenes] = useState(5000);
  const [minCells, setMinCells] = useState(3);
  const [maxMitoPercent, setMaxMitoPercent] = useState(20);
  const [nPcs, setNPcs] = useState(50);
  const [resolution, setResolution] = useState(0.5);
  const [annotationMethod, setAnnotationMethod] = useState<
    "celltypist" | "sctype" | "manual"
  >("celltypist");
  const [nNeighbors, setNNeighbors] = useState(15);

  const handleSubmit = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      runAnalysis.mutate(
        {
          datasetId,
          config: {
            minGenes,
            maxGenes,
            minCells,
            maxMitoPercent,
            nPcs,
            resolution,
            annotationMethod,
            nNeighbors,
          },
        },
        {
          onSuccess: (data) => onComplete(data.id),
        }
      );
    },
    [
      datasetId, minGenes, maxGenes, minCells, maxMitoPercent, nPcs,
      resolution, annotationMethod, nNeighbors, runAnalysis, onComplete,
    ]
  );

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <Settings2 className="inline h-4 w-4 mr-1.5" />
        Analysis Configuration
      </h3>
      <form onSubmit={handleSubmit} className="space-y-5">
        <div>
          <h4 className="text-xs font-semibold text-[var(--dgr-text-secondary)] uppercase tracking-wider mb-3">
            QC Thresholds
          </h4>
          <div className="grid gap-4 sm:grid-cols-4">
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">Min Genes/Cell</label>
              <input type="number" value={minGenes} onChange={(e) => setMinGenes(Number(e.target.value))} min={0} className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">Max Genes/Cell</label>
              <input type="number" value={maxGenes} onChange={(e) => setMaxGenes(Number(e.target.value))} min={0} className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">Min Cells/Gene</label>
              <input type="number" value={minCells} onChange={(e) => setMinCells(Number(e.target.value))} min={0} className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">Max Mito %</label>
              <input type="number" value={maxMitoPercent} onChange={(e) => setMaxMitoPercent(Number(e.target.value))} min={0} max={100} className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
            </div>
          </div>
        </div>

        <div>
          <h4 className="text-xs font-semibold text-[var(--dgr-text-secondary)] uppercase tracking-wider mb-3">
            Clustering & Annotation
          </h4>
          <div className="grid gap-4 sm:grid-cols-4">
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">Number of PCs</label>
              <input type="number" value={nPcs} onChange={(e) => setNPcs(Number(e.target.value))} min={1} className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">Resolution</label>
              <input type="number" value={resolution} onChange={(e) => setResolution(Number(e.target.value))} step={0.1} min={0.1} className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">Neighbors</label>
              <input type="number" value={nNeighbors} onChange={(e) => setNNeighbors(Number(e.target.value))} min={1} className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">Annotation Method</label>
              <select value={annotationMethod} onChange={(e) => setAnnotationMethod(e.target.value as typeof annotationMethod)} className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500">
                <option value="celltypist">CellTypist</option>
                <option value="sctype">scType</option>
                <option value="manual">Manual</option>
              </select>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="submit"
            disabled={runAnalysis.isPending}
            className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
          >
            {runAnalysis.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Play className="h-4 w-4" />
            )}
            Run Analysis
          </button>
          {runAnalysis.isError && (
            <span className="text-xs text-red-500">Failed to start analysis.</span>
          )}
        </div>
      </form>
    </div>
  );
}

function AnalysisResults({ analysisId }: { analysisId: string }) {
  const { data: analysis, isLoading } = useScRNAAnalysis(analysisId);

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading analysis..." />;
  }

  if (!analysis) {
    return (
      <EmptyState
        icon={Microscope}
        title="Analysis not found"
        description="The requested analysis could not be found."
      />
    );
  }

  if (analysis.status === "running") {
    return (
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-8 text-center">
        <Loader2 className="h-8 w-8 animate-spin text-accent-500 mx-auto" />
        <p className="mt-4 text-sm font-medium text-[var(--dgr-text)]">
          Analysis in progress...
        </p>
        <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
          This may take several minutes depending on dataset size.
        </p>
      </div>
    );
  }

  if (analysis.status === "failed") {
    return (
      <EmptyState
        icon={AlertCircle}
        title="Analysis failed"
        description="The analysis encountered an error. Please check your configuration and try again."
      />
    );
  }

  return (
    <div className="space-y-4">
      {/* QC Metrics */}
      {analysis.qcMetrics && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            <CheckCircle2 className="inline h-4 w-4 mr-1.5" />
            QC Metrics
          </h3>
          <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {[
              { label: "Cells (before)", value: analysis.qcMetrics.totalCellsBefore.toLocaleString() },
              { label: "Cells (after QC)", value: analysis.qcMetrics.totalCellsAfter.toLocaleString() },
              { label: "Median Genes/Cell", value: analysis.qcMetrics.medianGenesPerCell.toLocaleString() },
              { label: "Median UMIs/Cell", value: analysis.qcMetrics.medianUMIsPerCell.toLocaleString() },
              { label: "Median Mito %", value: `${analysis.qcMetrics.medianMitoPercent.toFixed(1)}%` },
              { label: "Doublet Rate", value: `${(analysis.qcMetrics.doubletRate * 100).toFixed(1)}%` },
            ].map((m) => (
              <div key={m.label} className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center">
                <p className="text-[10px] text-[var(--dgr-text-secondary)]">{m.label}</p>
                <p className="text-sm font-bold text-[var(--dgr-text)]">{m.value}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* UMAP Visualization Placeholder */}
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
        <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
          UMAP / tSNE Visualization
        </h3>
        <div className="relative h-80 w-full rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] flex items-center justify-center">
          {analysis.umapCoordinatesUrl ? (
            <div className="text-center">
              <Microscope className="h-12 w-12 text-accent-500 mx-auto" />
              <p className="mt-3 text-sm font-medium text-[var(--dgr-text)]">
                UMAP Visualization
              </p>
              <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                {analysis.clusters?.length || 0} clusters |{" "}
                {analysis.qcMetrics?.totalCellsAfter.toLocaleString()} cells
              </p>
              <p className="mt-2 text-[10px] text-[var(--dgr-text-secondary)]">
                Interactive visualization renders from: {analysis.umapCoordinatesUrl}
              </p>
            </div>
          ) : (
            <div className="text-center">
              <Loader2 className="h-8 w-8 animate-spin text-surface-400 mx-auto" />
              <p className="mt-3 text-xs text-[var(--dgr-text-secondary)]">
                Generating UMAP coordinates...
              </p>
            </div>
          )}
        </div>
      </div>

      {/* Cluster Composition */}
      {analysis.clusters && analysis.clusters.length > 0 && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            <BarChart3 className="inline h-4 w-4 mr-1.5" />
            Cluster Composition
          </h3>

          {/* Horizontal bar chart */}
          <div className="space-y-2 mb-4">
            {(() => {
              const totalCells = analysis.clusters.reduce(
                (s, c) => s + c.cellCount,
                0
              );
              return analysis.clusters.map((cluster) => {
                const pct = (cluster.cellCount / totalCells) * 100;
                const colors = [
                  "bg-blue-500",
                  "bg-green-500",
                  "bg-purple-500",
                  "bg-orange-500",
                  "bg-red-500",
                  "bg-yellow-500",
                  "bg-pink-500",
                  "bg-indigo-500",
                  "bg-teal-500",
                  "bg-cyan-500",
                ];
                return (
                  <div key={cluster.clusterId} className="flex items-center gap-3">
                    <span className="w-24 text-[10px] text-[var(--dgr-text)] truncate">
                      C{cluster.clusterId}: {cluster.cellType}
                    </span>
                    <div className="flex-1 h-4 rounded-full bg-surface-200 dark:bg-surface-700">
                      <div
                        className={cn(
                          "h-4 rounded-full transition-all",
                          colors[cluster.clusterId % colors.length]
                        )}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <span className="w-16 text-right text-[10px] text-[var(--dgr-text-secondary)]">
                      {cluster.cellCount.toLocaleString()} ({pct.toFixed(1)}%)
                    </span>
                  </div>
                );
              });
            })()}
          </div>

          {/* Cell type annotation table */}
          <h4 className="text-xs font-medium text-[var(--dgr-text)] mb-2">
            Cell Type Annotations
          </h4>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--dgr-border)]">
                  <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Cluster</th>
                  <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Cell Type</th>
                  <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">Cells</th>
                  <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">Confidence</th>
                  <th className="pb-1 text-left font-medium text-[var(--dgr-text-secondary)]">Marker Genes</th>
                </tr>
              </thead>
              <tbody>
                {analysis.clusters.map((c) => (
                  <tr key={c.clusterId} className="border-b border-[var(--dgr-border)] last:border-0">
                    <td className="py-1.5 pr-3 font-medium text-[var(--dgr-text)]">{c.clusterId}</td>
                    <td className="py-1.5 pr-3 text-[var(--dgr-text)]">{c.cellType}</td>
                    <td className="py-1.5 pr-3 text-right text-[var(--dgr-text)]">{c.cellCount.toLocaleString()}</td>
                    <td className="py-1.5 pr-3 text-right">
                      <span className={cn("font-medium", c.confidenceScore >= 0.8 ? "text-green-600" : c.confidenceScore >= 0.5 ? "text-yellow-600" : "text-red-600")}>
                        {(c.confidenceScore * 100).toFixed(0)}%
                      </span>
                    </td>
                    <td className="py-1.5">
                      <div className="flex flex-wrap gap-1">
                        {c.markerGenes.slice(0, 5).map((g) => (
                          <span key={g} className="rounded bg-surface-100 px-1 py-0.5 text-[9px] text-[var(--dgr-text)] dark:bg-surface-800">{g}</span>
                        ))}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Differential Expression */}
      {analysis.differentialExpression && analysis.differentialExpression.length > 0 && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            <Table2 className="inline h-4 w-4 mr-1.5" />
            Differential Expression (Volcano Plot Data)
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--dgr-border)]">
                  <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Gene</th>
                  <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">Cluster</th>
                  <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">logFC</th>
                  <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">p-adj</th>
                  <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">% Expressed</th>
                  <th className="pb-1 text-center font-medium text-[var(--dgr-text-secondary)]">Significance</th>
                </tr>
              </thead>
              <tbody>
                {analysis.differentialExpression.slice(0, 30).map((de, i) => {
                  const sig =
                    de.adjustedPValue < 0.001 && Math.abs(de.logFoldChange) > 1;
                  return (
                    <tr key={i} className="border-b border-[var(--dgr-border)] last:border-0">
                      <td className="py-1.5 pr-3 font-medium text-[var(--dgr-text)]">{de.gene}</td>
                      <td className="py-1.5 pr-3 text-right text-[var(--dgr-text)]">{de.cluster}</td>
                      <td className={cn("py-1.5 pr-3 text-right font-medium", de.logFoldChange > 0 ? "text-red-600" : "text-blue-600")}>
                        {de.logFoldChange > 0 ? "+" : ""}{de.logFoldChange.toFixed(2)}
                      </td>
                      <td className="py-1.5 pr-3 text-right text-[var(--dgr-text)]">{de.adjustedPValue.toExponential(2)}</td>
                      <td className="py-1.5 pr-3 text-right text-[var(--dgr-text)]">{de.percentExpressed.toFixed(1)}%</td>
                      <td className="py-1.5 text-center">
                        {sig ? (
                          <span className="rounded bg-red-100 px-1.5 py-0.5 text-[9px] font-medium text-red-700 dark:bg-red-900/30 dark:text-red-400">DEG</span>
                        ) : (
                          <span className="text-[9px] text-[var(--dgr-text-secondary)]">NS</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Trajectory */}
      {analysis.trajectoryAvailable && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            <GitFork className="inline h-4 w-4 mr-1.5" />
            Trajectory Visualization
          </h3>
          <div className="h-48 w-full rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] flex items-center justify-center">
            <div className="text-center">
              <GitFork className="h-8 w-8 text-accent-500 mx-auto" />
              <p className="mt-2 text-xs text-[var(--dgr-text)]">
                Trajectory analysis available
              </p>
              <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                Pseudotime ordering and lineage inference computed
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Gene Regulatory Network */}
      {analysis.grnAvailable && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            <Network className="inline h-4 w-4 mr-1.5" />
            Gene Regulatory Network
          </h3>
          <div className="h-48 w-full rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] flex items-center justify-center">
            <div className="text-center">
              <Network className="h-8 w-8 text-accent-500 mx-auto" />
              <p className="mt-2 text-xs text-[var(--dgr-text)]">
                GRN inference available
              </p>
              <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                Transcription factor activity and regulatory connections inferred via SCENIC
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
