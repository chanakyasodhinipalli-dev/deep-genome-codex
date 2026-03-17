"use client";

import {
  useRef,
  useEffect,
  useState,
  useCallback,
  type RefObject,
} from "react";
import {
  Camera,
  RotateCcw,
  ZoomIn,
  ZoomOut,
  Palette,
  Box,
  Circle,
  Layers,
} from "lucide-react";
import { cn } from "@/lib/utils";

export interface StructureAnnotation {
  id: string;
  type:
    | "binding_site"
    | "variant_hotspot"
    | "domain_boundary"
    | "active_site"
    | "mutation";
  residueRange: [number, number];
  label: string;
  color: string;
  description?: string;
  confidence?: number;
}

export type ColorMode = "default" | "plddt" | "domains";
export type RepresentationType = "cartoon" | "surface" | "ball-and-stick";

interface MolstarViewerProps {
  pdbData: string;
  annotations?: StructureAnnotation[];
  colorMode?: ColorMode;
  plddt?: number[];
  qualityMetrics?: {
    meanPlddt: number;
    percentHighConfidence: number;
    clashScore?: number;
  };
  modelInfo?: {
    model: string;
    confidence: number;
    sequenceLength: number;
  };
  className?: string;
}

/**
 * Lazily loads and initializes a Mol* viewer instance.
 * Mol* is dynamically imported to avoid SSR issues and reduce initial bundle size.
 */
async function initMolstar(
  container: HTMLDivElement,
  pdbData: string,
  colorMode: ColorMode,
  annotations: StructureAnnotation[]
) {
  const molstar = await import("molstar/lib/mol-plugin-ui");
  const { PluginUIContext } = molstar;
  const { DefaultPluginUISpec } = await import(
    "molstar/lib/mol-plugin-ui/spec"
  );
  const { PluginCommands } = await import(
    "molstar/lib/mol-plugin/commands"
  );

  const spec = DefaultPluginUISpec();
  const plugin = new PluginUIContext(spec);
  await plugin.init();

  if (!container.firstChild) {
    plugin.mount(container);
  }

  // Load PDB data
  const data = await plugin.builders.data.rawData({
    data: pdbData,
    label: "structure",
  });

  const trajectory = await plugin.builders.structure.parseTrajectory(data, "pdb");
  const model = await plugin.builders.structure.createModel(trajectory);
  const structure = await plugin.builders.structure.createStructure(model);

  // Apply representation
  await plugin.builders.structure.representation.addRepresentation(
    structure,
    { type: "cartoon" }
  );

  return plugin;
}

function PlddtLegend() {
  const items = [
    { label: "Very high (>90)", color: "#0053d6" },
    { label: "Confident (70-90)", color: "#65cbf3" },
    { label: "Low (50-70)", color: "#ffdb13" },
    { label: "Very low (<50)", color: "#ff7d45" },
  ];

  return (
    <div className="space-y-1.5">
      <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--dgr-text-secondary)]">
        pLDDT Confidence
      </span>
      {items.map((item) => (
        <div key={item.label} className="flex items-center gap-2">
          <div
            className="h-3 w-3 rounded-sm"
            style={{ backgroundColor: item.color }}
          />
          <span className="text-[10px] text-[var(--dgr-text)]">
            {item.label}
          </span>
        </div>
      ))}
    </div>
  );
}

export function MolstarViewer({
  pdbData,
  annotations = [],
  colorMode = "default",
  plddt = [],
  qualityMetrics,
  modelInfo,
  className,
}: MolstarViewerProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const pluginRef = useRef<unknown>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [activeRepresentation, setActiveRepresentation] =
    useState<RepresentationType>("cartoon");
  const [activeColorMode, setActiveColorMode] =
    useState<ColorMode>(colorMode);
  const [showAnnotations, setShowAnnotations] = useState(true);

  // Initialize Mol* viewer
  useEffect(() => {
    if (!containerRef.current || !pdbData) return;

    let cancelled = false;

    setIsLoading(true);
    setLoadError(null);

    initMolstar(
      containerRef.current,
      pdbData,
      activeColorMode,
      showAnnotations ? annotations : []
    )
      .then((plugin) => {
        if (cancelled) {
          (plugin as { dispose?: () => void })?.dispose?.();
          return;
        }
        pluginRef.current = plugin;
        setIsLoading(false);
      })
      .catch((err) => {
        if (!cancelled) {
          console.error("Molstar init error:", err);
          setLoadError(
            "Failed to initialize 3D viewer. The Mol* library may not be installed."
          );
          setIsLoading(false);
        }
      });

    return () => {
      cancelled = true;
      if (pluginRef.current) {
        (pluginRef.current as { dispose?: () => void })?.dispose?.();
        pluginRef.current = null;
      }
    };
  }, [pdbData]);

  const handleScreenshot = useCallback(() => {
    const canvas = containerRef.current?.querySelector("canvas");
    if (!canvas) return;

    const link = document.createElement("a");
    link.download = "structure-screenshot.png";
    link.href = canvas.toDataURL("image/png");
    link.click();
  }, []);

  const handleResetView = useCallback(() => {
    const plugin = pluginRef.current as {
      canvas3d?: { requestCameraReset?: () => void };
    } | null;
    plugin?.canvas3d?.requestCameraReset?.();
  }, []);

  // Calculate pLDDT distribution
  const plddtDistribution = plddt.length > 0
    ? {
        veryHigh: plddt.filter((v) => v > 90).length,
        confident: plddt.filter((v) => v > 70 && v <= 90).length,
        low: plddt.filter((v) => v > 50 && v <= 70).length,
        veryLow: plddt.filter((v) => v <= 50).length,
        total: plddt.length,
      }
    : null;

  return (
    <div className={cn("flex gap-4", className)}>
      {/* Main viewer */}
      <div className="flex-1 space-y-3">
        {/* Controls toolbar */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]">
            <button
              onClick={() => setActiveRepresentation("cartoon")}
              className={cn(
                "flex items-center gap-1 px-3 py-1.5 text-xs font-medium transition-colors",
                activeRepresentation === "cartoon"
                  ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                  : "text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
              )}
              title="Cartoon"
            >
              <Layers className="h-3.5 w-3.5" />
              Cartoon
            </button>
            <button
              onClick={() => setActiveRepresentation("surface")}
              className={cn(
                "flex items-center gap-1 border-x border-[var(--dgr-border)] px-3 py-1.5 text-xs font-medium transition-colors",
                activeRepresentation === "surface"
                  ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                  : "text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
              )}
              title="Surface"
            >
              <Circle className="h-3.5 w-3.5" />
              Surface
            </button>
            <button
              onClick={() => setActiveRepresentation("ball-and-stick")}
              className={cn(
                "flex items-center gap-1 px-3 py-1.5 text-xs font-medium transition-colors",
                activeRepresentation === "ball-and-stick"
                  ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                  : "text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
              )}
              title="Ball and stick"
            >
              <Box className="h-3.5 w-3.5" />
              Ball & Stick
            </button>
          </div>

          <div className="flex items-center rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]">
            <button
              onClick={() => setActiveColorMode("default")}
              className={cn(
                "px-3 py-1.5 text-xs font-medium transition-colors",
                activeColorMode === "default"
                  ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                  : "text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
              )}
            >
              Default
            </button>
            <button
              onClick={() => setActiveColorMode("plddt")}
              className={cn(
                "border-x border-[var(--dgr-border)] px-3 py-1.5 text-xs font-medium transition-colors",
                activeColorMode === "plddt"
                  ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                  : "text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
              )}
            >
              pLDDT
            </button>
            <button
              onClick={() => setActiveColorMode("domains")}
              className={cn(
                "px-3 py-1.5 text-xs font-medium transition-colors",
                activeColorMode === "domains"
                  ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                  : "text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
              )}
            >
              Domains
            </button>
          </div>

          <div className="ml-auto flex items-center gap-1">
            <button
              onClick={handleResetView}
              className="rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 hover:text-[var(--dgr-text)] dark:hover:bg-surface-800"
              title="Reset view"
            >
              <RotateCcw className="h-4 w-4" />
            </button>
            <button
              onClick={handleScreenshot}
              className="rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 hover:text-[var(--dgr-text)] dark:hover:bg-surface-800"
              title="Screenshot"
            >
              <Camera className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Viewer container */}
        <div
          className="relative aspect-[4/3] w-full overflow-hidden rounded-xl border border-[var(--dgr-border)] bg-black"
        >
          {isLoading && (
            <div className="absolute inset-0 z-10 flex flex-col items-center justify-center bg-black/80">
              <div className="h-8 w-8 animate-spin rounded-full border-2 border-accent-500 border-t-transparent" />
              <p className="mt-3 text-sm text-white/70">
                Loading 3D viewer...
              </p>
            </div>
          )}
          {loadError && (
            <div className="absolute inset-0 z-10 flex flex-col items-center justify-center bg-surface-900 p-6 text-center">
              <Box className="mb-3 h-10 w-10 text-surface-500" />
              <p className="text-sm font-medium text-white">{loadError}</p>
              <p className="mt-2 text-xs text-surface-400">
                Ensure molstar is installed: npm install molstar
              </p>
            </div>
          )}
          <div
            ref={containerRef}
            className="h-full w-full"
            style={{ minHeight: 400 }}
          />
        </div>

        {/* Annotations list */}
        {annotations.length > 0 && (
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <h4 className="text-xs font-semibold text-[var(--dgr-text)]">
                AI Annotations ({annotations.length})
              </h4>
              <button
                onClick={() => setShowAnnotations(!showAnnotations)}
                className="text-[10px] text-accent-500 hover:text-accent-600"
              >
                {showAnnotations ? "Hide" : "Show"}
              </button>
            </div>
            {showAnnotations && (
              <div className="grid gap-2 sm:grid-cols-2">
                {annotations.map((ann) => (
                  <div
                    key={ann.id}
                    className="flex items-start gap-2 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-3 py-2"
                  >
                    <div
                      className="mt-0.5 h-3 w-3 shrink-0 rounded-sm"
                      style={{ backgroundColor: ann.color }}
                    />
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="text-xs font-medium text-[var(--dgr-text)]">
                          {ann.label}
                        </span>
                        <span className="rounded bg-surface-100 px-1 py-0.5 text-[9px] text-[var(--dgr-text-secondary)] dark:bg-surface-800">
                          {ann.type.replace("_", " ")}
                        </span>
                      </div>
                      <span className="text-[10px] text-[var(--dgr-text-secondary)]">
                        Residues {ann.residueRange[0]}-{ann.residueRange[1]}
                      </span>
                      {ann.description && (
                        <p className="mt-0.5 text-[10px] text-[var(--dgr-text-secondary)]">
                          {ann.description}
                        </p>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Side panel: Quality metrics & model info */}
      <div className="hidden w-64 shrink-0 space-y-4 lg:block">
        {modelInfo && (
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4 space-y-3">
            <h4 className="text-xs font-semibold text-[var(--dgr-text)]">
              Model Info
            </h4>
            <div className="space-y-2 text-xs">
              <div className="flex justify-between">
                <span className="text-[var(--dgr-text-secondary)]">Model</span>
                <span className="font-medium text-[var(--dgr-text)]">
                  {modelInfo.model}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--dgr-text-secondary)]">
                  Confidence
                </span>
                <span className="font-medium text-[var(--dgr-text)]">
                  {(modelInfo.confidence * 100).toFixed(1)}%
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--dgr-text-secondary)]">
                  Sequence Length
                </span>
                <span className="font-medium text-[var(--dgr-text)]">
                  {modelInfo.sequenceLength} aa
                </span>
              </div>
            </div>
          </div>
        )}

        {qualityMetrics && (
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4 space-y-3">
            <h4 className="text-xs font-semibold text-[var(--dgr-text)]">
              Quality Metrics
            </h4>
            <div className="space-y-2 text-xs">
              <div>
                <div className="flex justify-between">
                  <span className="text-[var(--dgr-text-secondary)]">
                    Mean pLDDT
                  </span>
                  <span
                    className={cn(
                      "font-medium",
                      qualityMetrics.meanPlddt >= 70
                        ? "text-green-600 dark:text-green-400"
                        : qualityMetrics.meanPlddt >= 50
                          ? "text-yellow-600 dark:text-yellow-400"
                          : "text-red-600 dark:text-red-400"
                    )}
                  >
                    {qualityMetrics.meanPlddt.toFixed(1)}
                  </span>
                </div>
                <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-surface-200 dark:bg-surface-700">
                  <div
                    className={cn(
                      "h-full rounded-full",
                      qualityMetrics.meanPlddt >= 70
                        ? "bg-green-500"
                        : qualityMetrics.meanPlddt >= 50
                          ? "bg-yellow-500"
                          : "bg-red-500"
                    )}
                    style={{
                      width: `${Math.min(qualityMetrics.meanPlddt, 100)}%`,
                    }}
                  />
                </div>
              </div>

              <div className="flex justify-between">
                <span className="text-[var(--dgr-text-secondary)]">
                  High Confidence
                </span>
                <span className="font-medium text-[var(--dgr-text)]">
                  {(qualityMetrics.percentHighConfidence * 100).toFixed(1)}%
                </span>
              </div>

              {qualityMetrics.clashScore !== undefined && (
                <div className="flex justify-between">
                  <span className="text-[var(--dgr-text-secondary)]">
                    Clash Score
                  </span>
                  <span className="font-medium text-[var(--dgr-text)]">
                    {qualityMetrics.clashScore.toFixed(2)}
                  </span>
                </div>
              )}
            </div>
          </div>
        )}

        {plddtDistribution && (
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4 space-y-3">
            <h4 className="text-xs font-semibold text-[var(--dgr-text)]">
              pLDDT Distribution
            </h4>
            <div className="space-y-1.5">
              {[
                {
                  label: "Very high (>90)",
                  count: plddtDistribution.veryHigh,
                  color: "#0053d6",
                },
                {
                  label: "Confident (70-90)",
                  count: plddtDistribution.confident,
                  color: "#65cbf3",
                },
                {
                  label: "Low (50-70)",
                  count: plddtDistribution.low,
                  color: "#ffdb13",
                },
                {
                  label: "Very low (<50)",
                  count: plddtDistribution.veryLow,
                  color: "#ff7d45",
                },
              ].map((item) => (
                <div key={item.label}>
                  <div className="flex items-center justify-between text-[10px]">
                    <div className="flex items-center gap-1.5">
                      <div
                        className="h-2.5 w-2.5 rounded-sm"
                        style={{ backgroundColor: item.color }}
                      />
                      <span className="text-[var(--dgr-text-secondary)]">
                        {item.label}
                      </span>
                    </div>
                    <span className="font-medium text-[var(--dgr-text)]">
                      {item.count} (
                      {(
                        (item.count / plddtDistribution.total) *
                        100
                      ).toFixed(0)}
                      %)
                    </span>
                  </div>
                  <div className="mt-0.5 h-1 overflow-hidden rounded-full bg-surface-200 dark:bg-surface-700">
                    <div
                      className="h-full rounded-full"
                      style={{
                        backgroundColor: item.color,
                        width: `${
                          (item.count / plddtDistribution.total) * 100
                        }%`,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {activeColorMode === "plddt" && <PlddtLegend />}
      </div>
    </div>
  );
}
