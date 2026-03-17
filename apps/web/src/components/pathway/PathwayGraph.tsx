"use client";

import { useRef, useEffect, useState, useCallback } from "react";
import {
  Download,
  ZoomIn,
  ZoomOut,
  Maximize2,
  Info,
  Target,
  BookOpen,
  Pill,
} from "lucide-react";
import { cn } from "@/lib/utils";

export interface PathwayNode {
  id: string;
  name: string;
  type: "gene" | "protein" | "metabolite" | "complex" | "drug" | "disease";
  expressionLevel: number | null;
  isDrugTarget: boolean;
  degree: number;
  metadata: Record<string, unknown>;
}

export interface PathwayEdge {
  id: string;
  source: string;
  target: string;
  interactionType:
    | "physical"
    | "functional"
    | "regulatory"
    | "catalytic"
    | "inhibitory";
  confidenceScore: number;
  dataSource: string;
  metadata: Record<string, unknown>;
}

interface PathwayGraphProps {
  nodes: PathwayNode[];
  edges: PathwayEdge[];
  onNodeSelect: (nodeId: string) => void;
  selectedNodeId?: string;
  aiSummary?: string;
  className?: string;
}

const NODE_TYPE_SHAPES: Record<string, string> = {
  gene: "ellipse",
  protein: "round-rectangle",
  metabolite: "diamond",
  complex: "hexagon",
  drug: "star",
  disease: "triangle",
};

function expressionToColor(level: number | null): string {
  if (level === null) return "#94a3b8";
  // Blue (low/downregulated) to red (high/upregulated) gradient
  const clamped = Math.max(-3, Math.min(3, level));
  const normalized = (clamped + 3) / 6; // 0..1
  const r = Math.round(normalized * 255);
  const b = Math.round((1 - normalized) * 255);
  const g = Math.round(Math.max(0, 1 - Math.abs(normalized - 0.5) * 2) * 100);
  return `rgb(${r}, ${g}, ${b})`;
}

async function initCytoscape(
  container: HTMLDivElement,
  nodes: PathwayNode[],
  edges: PathwayEdge[],
  onNodeTap: (nodeId: string) => void,
  onEdgeTap: (edgeId: string) => void
) {
  const cy = (await import("cytoscape")).default;
  const coseBilkent = (await import("cytoscape-cose-bilkent")).default;

  cy.use(coseBilkent);

  const cyNodes = nodes.map((node) => ({
    data: {
      id: node.id,
      label: node.name,
      type: node.type,
      expressionLevel: node.expressionLevel,
      isDrugTarget: node.isDrugTarget,
      degree: node.degree,
      bgColor: expressionToColor(node.expressionLevel),
      borderColor: node.isDrugTarget ? "#f59e0b" : "#64748b",
      borderWidth: node.isDrugTarget ? 3 : 1,
      nodeShape: NODE_TYPE_SHAPES[node.type] || "ellipse",
    },
  }));

  const cyEdges = edges.map((edge) => ({
    data: {
      id: edge.id,
      source: edge.source,
      target: edge.target,
      interactionType: edge.interactionType,
      confidence: edge.confidenceScore,
      width: Math.max(1, edge.confidenceScore * 4),
      lineStyle:
        edge.interactionType === "inhibitory" ? "dashed" : "solid",
      edgeColor:
        edge.interactionType === "physical"
          ? "#3b82f6"
          : edge.interactionType === "functional"
            ? "#22c55e"
            : edge.interactionType === "regulatory"
              ? "#a855f7"
              : edge.interactionType === "catalytic"
                ? "#f97316"
                : "#ef4444",
    },
  }));

  const instance = cy({
    container,
    elements: [...cyNodes, ...cyEdges],
    style: [
      {
        selector: "node",
        style: {
          label: "data(label)",
          "background-color": "data(bgColor)",
          "border-color": "data(borderColor)",
          "border-width": "data(borderWidth)",
          shape: "data(nodeShape)" as unknown as "ellipse",
          width: 50,
          height: 50,
          "font-size": "10px",
          "text-valign": "bottom",
          "text-margin-y": 5,
          color: "#cbd5e1",
          "text-outline-color": "#0f172a",
          "text-outline-width": 1,
        },
      },
      {
        selector: "node:selected",
        style: {
          "border-color": "#6366f1",
          "border-width": 3,
          "overlay-opacity": 0.1,
          "overlay-color": "#6366f1",
        },
      },
      {
        selector: "edge",
        style: {
          width: "data(width)",
          "line-color": "data(edgeColor)",
          "line-style": "data(lineStyle)" as unknown as "solid",
          "target-arrow-color": "data(edgeColor)",
          "target-arrow-shape": "triangle",
          "curve-style": "bezier",
          opacity: 0.7,
        },
      },
      {
        selector: "edge:selected",
        style: {
          opacity: 1,
          width: 4,
        },
      },
    ],
    layout: {
      name: "cose-bilkent",
      animate: true,
      animationDuration: 1000,
      nodeDimensionsIncludeLabels: true,
      idealEdgeLength: 120,
      nodeRepulsion: 8000,
      gravity: 0.25,
      numIter: 2500,
      tile: true,
    } as unknown as cytoscape.LayoutOptions,
  });

  instance.on("tap", "node", (evt: { target: { id: () => string } }) => {
    onNodeTap(evt.target.id());
  });

  instance.on("tap", "edge", (evt: { target: { id: () => string } }) => {
    onEdgeTap(evt.target.id());
  });

  return instance;
}

export function PathwayGraph({
  nodes,
  edges,
  onNodeSelect,
  selectedNodeId,
  aiSummary,
  className,
}: PathwayGraphProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<unknown>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<PathwayEdge | null>(null);
  const [showSummary, setShowSummary] = useState(false);

  const handleNodeTap = useCallback(
    (nodeId: string) => {
      setSelectedEdge(null);
      onNodeSelect(nodeId);
    },
    [onNodeSelect]
  );

  const handleEdgeTap = useCallback(
    (edgeId: string) => {
      const edge = edges.find((e) => e.id === edgeId);
      setSelectedEdge(edge ?? null);
    },
    [edges]
  );

  useEffect(() => {
    if (!containerRef.current || nodes.length === 0) return;

    let cancelled = false;
    setIsLoading(true);
    setLoadError(null);

    initCytoscape(
      containerRef.current,
      nodes,
      edges,
      handleNodeTap,
      handleEdgeTap
    )
      .then((instance) => {
        if (cancelled) {
          (instance as { destroy?: () => void })?.destroy?.();
          return;
        }
        cyRef.current = instance;
        setIsLoading(false);
      })
      .catch((err) => {
        if (!cancelled) {
          console.error("Cytoscape init error:", err);
          setLoadError(
            "Failed to initialize pathway graph. Ensure cytoscape is installed."
          );
          setIsLoading(false);
        }
      });

    return () => {
      cancelled = true;
      if (cyRef.current) {
        (cyRef.current as { destroy?: () => void })?.destroy?.();
        cyRef.current = null;
      }
    };
  }, [nodes, edges, handleNodeTap, handleEdgeTap]);

  // Highlight selected node
  useEffect(() => {
    const cy = cyRef.current as {
      nodes: (sel?: string) => { select: () => void; unselect: () => void };
    } | null;
    if (!cy) return;
    cy.nodes().unselect();
    if (selectedNodeId) {
      cy.nodes(`#${selectedNodeId}`).select();
    }
  }, [selectedNodeId]);

  const handleZoomIn = useCallback(() => {
    const cy = cyRef.current as {
      zoom: (val?: unknown) => number;
      zoomingEnabled: () => boolean;
    } | null;
    if (cy) {
      const currentZoom = cy.zoom();
      (cy as unknown as { zoom: (opts: { level: number }) => void }).zoom({
        level: currentZoom * 1.3,
      });
    }
  }, []);

  const handleZoomOut = useCallback(() => {
    const cy = cyRef.current as {
      zoom: (val?: unknown) => number;
    } | null;
    if (cy) {
      const currentZoom = cy.zoom();
      (cy as unknown as { zoom: (opts: { level: number }) => void }).zoom({
        level: currentZoom / 1.3,
      });
    }
  }, []);

  const handleFit = useCallback(() => {
    const cy = cyRef.current as {
      fit: (padding?: number) => void;
    } | null;
    cy?.fit(30);
  }, []);

  const handleExport = useCallback(
    (format: "png" | "svg") => {
      const cy = cyRef.current as {
        png: (opts?: { full: boolean; scale: number }) => string;
        svg: (opts?: { full: boolean; scale: number }) => string;
      } | null;
      if (!cy) return;

      if (format === "png") {
        const dataUrl = cy.png({ full: true, scale: 2 });
        const link = document.createElement("a");
        link.download = "pathway-graph.png";
        link.href = dataUrl;
        link.click();
      } else {
        const svgData = cy.svg({ full: true, scale: 1 });
        const blob = new Blob([svgData], { type: "image/svg+xml" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.download = "pathway-graph.svg";
        link.href = url;
        link.click();
        URL.revokeObjectURL(url);
      }
    },
    []
  );

  const selectedNode = selectedNodeId
    ? nodes.find((n) => n.id === selectedNodeId)
    : null;

  if (nodes.length === 0) {
    return (
      <div
        className={cn(
          "flex items-center justify-center rounded-xl border border-dashed border-[var(--dgr-border)] py-16 text-sm text-[var(--dgr-text-secondary)]",
          className
        )}
      >
        No pathway data to display
      </div>
    );
  }

  return (
    <div className={cn("space-y-3", className)}>
      {/* Controls */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1">
          <button
            onClick={handleZoomIn}
            className="rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 hover:text-[var(--dgr-text)] dark:hover:bg-surface-800"
            title="Zoom in"
          >
            <ZoomIn className="h-4 w-4" />
          </button>
          <button
            onClick={handleZoomOut}
            className="rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 hover:text-[var(--dgr-text)] dark:hover:bg-surface-800"
            title="Zoom out"
          >
            <ZoomOut className="h-4 w-4" />
          </button>
          <button
            onClick={handleFit}
            className="rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 hover:text-[var(--dgr-text)] dark:hover:bg-surface-800"
            title="Fit to view"
          >
            <Maximize2 className="h-4 w-4" />
          </button>
          {aiSummary && (
            <button
              onClick={() => setShowSummary(!showSummary)}
              className={cn(
                "ml-2 flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs font-medium transition-colors",
                showSummary
                  ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                  : "text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
              )}
            >
              <Info className="h-3.5 w-3.5" />
              AI Summary
            </button>
          )}
        </div>

        <div className="flex items-center gap-1">
          <button
            onClick={() => handleExport("png")}
            className="flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs font-medium text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
          >
            <Download className="h-3.5 w-3.5" />
            PNG
          </button>
          <button
            onClick={() => handleExport("svg")}
            className="flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs font-medium text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
          >
            <Download className="h-3.5 w-3.5" />
            SVG
          </button>
        </div>
      </div>

      {/* AI Summary panel */}
      {showSummary && aiSummary && (
        <div className="rounded-xl border border-accent-200 bg-accent-50 p-4 text-sm text-accent-800 dark:border-accent-800 dark:bg-accent-900/20 dark:text-accent-300">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-accent-700 dark:text-accent-400">
            <Info className="h-3.5 w-3.5" />
            AI Pathway Impact Summary
          </div>
          <p className="mt-2 text-xs leading-relaxed">{aiSummary}</p>
        </div>
      )}

      {/* Graph container */}
      <div className="relative">
        <div
          ref={containerRef}
          className="h-[500px] w-full rounded-xl border border-[var(--dgr-border)] bg-surface-900"
        />
        {isLoading && (
          <div className="absolute inset-0 z-10 flex items-center justify-center rounded-xl bg-surface-900/90">
            <div className="text-center">
              <div className="mx-auto h-8 w-8 animate-spin rounded-full border-2 border-accent-500 border-t-transparent" />
              <p className="mt-3 text-sm text-white/70">
                Laying out network...
              </p>
            </div>
          </div>
        )}
        {loadError && (
          <div className="absolute inset-0 z-10 flex flex-col items-center justify-center rounded-xl bg-surface-900 p-6 text-center">
            <Target className="mb-3 h-10 w-10 text-surface-500" />
            <p className="text-sm font-medium text-white">{loadError}</p>
          </div>
        )}
      </div>

      {/* Legend */}
      <div className="flex flex-wrap items-center gap-4 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-4 py-2.5">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--dgr-text-secondary)]">
          Expression
        </span>
        <div className="flex items-center gap-1">
          <div className="h-3 w-3 rounded-full bg-blue-500" />
          <span className="text-[10px] text-[var(--dgr-text-secondary)]">
            Down
          </span>
        </div>
        <div className="flex items-center gap-1">
          <div className="h-3 w-3 rounded-full bg-gray-400" />
          <span className="text-[10px] text-[var(--dgr-text-secondary)]">
            Neutral
          </span>
        </div>
        <div className="flex items-center gap-1">
          <div className="h-3 w-3 rounded-full bg-red-500" />
          <span className="text-[10px] text-[var(--dgr-text-secondary)]">
            Up
          </span>
        </div>
        <div className="h-3 w-px bg-[var(--dgr-border)]" />
        <div className="flex items-center gap-1">
          <div className="h-3 w-3 rounded-full border-2 border-amber-500 bg-surface-200" />
          <span className="text-[10px] text-[var(--dgr-text-secondary)]">
            Drug Target
          </span>
        </div>
        <div className="h-3 w-px bg-[var(--dgr-border)]" />
        <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--dgr-text-secondary)]">
          Edges
        </span>
        <div className="flex items-center gap-1">
          <div className="h-0.5 w-3 bg-blue-500" />
          <span className="text-[10px] text-[var(--dgr-text-secondary)]">
            Physical
          </span>
        </div>
        <div className="flex items-center gap-1">
          <div className="h-0.5 w-3 bg-green-500" />
          <span className="text-[10px] text-[var(--dgr-text-secondary)]">
            Functional
          </span>
        </div>
        <div className="flex items-center gap-1">
          <div className="h-0.5 w-3 bg-purple-500" />
          <span className="text-[10px] text-[var(--dgr-text-secondary)]">
            Regulatory
          </span>
        </div>
      </div>

      {/* Detail panels */}
      <div className="grid gap-4 lg:grid-cols-2">
        {/* Node detail */}
        {selectedNode && (
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4 space-y-3">
            <div className="flex items-center gap-2">
              <div
                className="h-4 w-4 rounded-full"
                style={{
                  backgroundColor: expressionToColor(
                    selectedNode.expressionLevel
                  ),
                }}
              />
              <h4 className="text-sm font-semibold text-[var(--dgr-text)]">
                {selectedNode.name}
              </h4>
              <span className="rounded bg-surface-100 px-1.5 py-0.5 text-[10px] font-medium text-[var(--dgr-text-secondary)] dark:bg-surface-800">
                {selectedNode.type}
              </span>
              {selectedNode.isDrugTarget && (
                <span className="flex items-center gap-0.5 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-700 dark:bg-amber-900/30 dark:text-amber-400">
                  <Pill className="h-2.5 w-2.5" />
                  Drug Target
                </span>
              )}
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <span className="text-[var(--dgr-text-secondary)]">
                  Expression
                </span>
                <div className="mt-0.5 font-medium text-[var(--dgr-text)]">
                  {selectedNode.expressionLevel !== null
                    ? `${selectedNode.expressionLevel > 0 ? "+" : ""}${selectedNode.expressionLevel.toFixed(2)} log2FC`
                    : "N/A"}
                </div>
              </div>
              <div>
                <span className="text-[var(--dgr-text-secondary)]">
                  Connections
                </span>
                <div className="mt-0.5 font-medium text-[var(--dgr-text)]">
                  {selectedNode.degree}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Edge detail */}
        {selectedEdge && (
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4 space-y-3">
            <h4 className="text-sm font-semibold text-[var(--dgr-text)]">
              Interaction Detail
            </h4>
            <div className="space-y-2 text-xs">
              <div className="flex justify-between">
                <span className="text-[var(--dgr-text-secondary)]">Source</span>
                <span className="font-medium text-[var(--dgr-text)]">
                  {nodes.find((n) => n.id === selectedEdge.source)?.name ??
                    selectedEdge.source}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--dgr-text-secondary)]">Target</span>
                <span className="font-medium text-[var(--dgr-text)]">
                  {nodes.find((n) => n.id === selectedEdge.target)?.name ??
                    selectedEdge.target}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--dgr-text-secondary)]">Type</span>
                <span className="font-medium capitalize text-[var(--dgr-text)]">
                  {selectedEdge.interactionType}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--dgr-text-secondary)]">
                  Confidence
                </span>
                <span className="font-medium text-[var(--dgr-text)]">
                  {(selectedEdge.confidenceScore * 100).toFixed(0)}%
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--dgr-text-secondary)]">
                  Data Source
                </span>
                <span className="font-medium text-[var(--dgr-text)]">
                  {selectedEdge.dataSource}
                </span>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
