"use client";

import { useState, useCallback } from "react";
import {
  FlaskConical,
  Loader2,
  AlertCircle,
  CheckCircle2,
  XCircle,
  Plus,
  ArrowLeft,
  Clock,
  Wifi,
  WifiOff,
  Send,
  RefreshCw,
  Link2,
  AlertTriangle,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  usePlatforms,
  useCheckConnectivity,
  useExperiments,
  useExperiment,
  useCreateExperiment,
  useSubmitExperiment,
  useCancelExperiment,
  useExperimentResults,
  useExperimentStatus,
  useSyncToBenchling,
  useLinkAnalysis,
  useValidateProtocol,
  type ExperimentStatus,
  type PlatformType,
  type ExperimentFilters,
  type ConnectivityStatus,
} from "@/lib/api/wetlab";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";

const EXP_STATUS_COLORS: Record<ExperimentStatus, string> = {
  draft: "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400",
  validated: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
  submitted: "bg-indigo-100 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-400",
  queued: "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
  running: "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400",
  completed: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
  failed: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
  cancelled: "bg-surface-100 text-surface-500 dark:bg-surface-800 dark:text-surface-500",
};

const CONNECTIVITY_COLORS: Record<ConnectivityStatus, { dot: string; text: string }> = {
  connected: { dot: "bg-green-500", text: "text-green-600 dark:text-green-400" },
  disconnected: { dot: "bg-red-500", text: "text-red-600 dark:text-red-400" },
  error: { dot: "bg-red-500", text: "text-red-600 dark:text-red-400" },
  maintenance: { dot: "bg-yellow-500", text: "text-yellow-600 dark:text-yellow-400" },
};

type ViewMode = "list" | "detail" | "create";

export default function WetlabPage() {
  const [view, setView] = useState<ViewMode>("list");
  const [selectedExpId, setSelectedExpId] = useState<string | null>(null);
  const [projectId] = useState("default");
  const [filters, setFilters] = useState<ExperimentFilters>({});

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          {view !== "list" && (
            <button
              onClick={() => {
                setView("list");
                setSelectedExpId(null);
              }}
              className="flex items-center gap-1 text-xs text-accent-500 hover:text-accent-400 mb-2"
            >
              <ArrowLeft className="h-3 w-3" />
              Back
            </button>
          )}
          <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
            Wet-lab Integration
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            Connect robotic platforms, manage experiments, and bridge
            computational to physical workflows.
          </p>
        </div>
        {view === "list" && (
          <button
            onClick={() => setView("create")}
            className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-4 py-2 text-sm font-medium text-white hover:bg-accent-700"
          >
            <Plus className="h-4 w-4" />
            New Experiment
          </button>
        )}
      </div>

      <PlatformsPanel />

      {view === "list" && (
        <ExperimentsList
          projectId={projectId}
          filters={filters}
          setFilters={setFilters}
          onSelect={(id) => {
            setSelectedExpId(id);
            setView("detail");
          }}
        />
      )}
      {view === "create" && (
        <CreateExperimentForm
          projectId={projectId}
          onComplete={() => setView("list")}
        />
      )}
      {view === "detail" && selectedExpId && (
        <ExperimentDetail experimentId={selectedExpId} />
      )}
    </div>
  );
}

function PlatformsPanel() {
  const { data: platforms, isLoading } = usePlatforms();
  const checkConn = useCheckConnectivity();

  if (isLoading) return null;
  if (!platforms || platforms.length === 0) return null;

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        Connected Platforms
      </h3>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {platforms.map((platform) => {
          const conn = CONNECTIVITY_COLORS[platform.status];
          return (
            <div
              key={platform.id}
              className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3"
            >
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2">
                  <div className={cn("h-2.5 w-2.5 rounded-full", conn.dot)} />
                  <h4 className="text-xs font-semibold text-[var(--dgr-text)]">
                    {platform.name}
                  </h4>
                </div>
                {platform.status === "connected" ? (
                  <Wifi className="h-3.5 w-3.5 text-green-500" />
                ) : (
                  <WifiOff className="h-3.5 w-3.5 text-red-500" />
                )}
              </div>
              <div className="space-y-0.5 text-[10px]">
                <div className="flex justify-between">
                  <span className="text-[var(--dgr-text-secondary)]">
                    Status
                  </span>
                  <span className={cn("font-medium capitalize", conn.text)}>
                    {platform.status}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[var(--dgr-text-secondary)]">
                    Location
                  </span>
                  <span className="text-[var(--dgr-text)]">
                    {platform.location}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[var(--dgr-text-secondary)]">
                    Firmware
                  </span>
                  <span className="text-[var(--dgr-text)]">
                    {platform.firmwareVersion}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[var(--dgr-text-secondary)]">
                    Last Seen
                  </span>
                  <span className="text-[var(--dgr-text)]">
                    {formatDate(platform.lastSeenAt)}
                  </span>
                </div>
              </div>
              <div className="mt-2 flex flex-wrap gap-1">
                {platform.capabilities.slice(0, 3).map((cap) => (
                  <span
                    key={cap}
                    className="rounded bg-surface-100 px-1.5 py-0.5 text-[9px] text-[var(--dgr-text-secondary)] dark:bg-surface-800"
                  >
                    {cap}
                  </span>
                ))}
              </div>
              <button
                onClick={() => checkConn.mutate(platform.type)}
                disabled={checkConn.isPending}
                className="mt-2 flex items-center gap-1 text-[10px] text-accent-500 hover:text-accent-400"
              >
                <RefreshCw
                  className={cn(
                    "h-3 w-3",
                    checkConn.isPending && "animate-spin"
                  )}
                />
                Test Connection
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function ExperimentsList({
  projectId,
  filters,
  setFilters,
  onSelect,
}: {
  projectId: string;
  filters: ExperimentFilters;
  setFilters: React.Dispatch<React.SetStateAction<ExperimentFilters>>;
  onSelect: (id: string) => void;
}) {
  const { data: experiments, isLoading } = useExperiments(projectId, filters);

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading experiments..." />;
  }

  return (
    <div>
      <div className="flex gap-3 mb-4">
        <select
          value={filters.status || ""}
          onChange={(e) =>
            setFilters((f) => ({
              ...f,
              status: (e.target.value as ExperimentStatus) || undefined,
            }))
          }
          className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
        >
          <option value="">All Statuses</option>
          <option value="draft">Draft</option>
          <option value="submitted">Submitted</option>
          <option value="running">Running</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      {!experiments || experiments.length === 0 ? (
        <EmptyState
          icon={FlaskConical}
          title="No experiments"
          description="Create an experiment to start bridging computational and physical workflows."
        />
      ) : (
        <div className="space-y-3">
          {experiments.map((exp) => (
            <button
              key={exp.id}
              onClick={() => onSelect(exp.id)}
              className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4 text-left hover:border-accent-500/50 transition-colors"
            >
              <div className="flex items-start justify-between">
                <div>
                  <h4 className="text-sm font-semibold text-[var(--dgr-text)]">
                    {exp.name}
                  </h4>
                  <p className="text-[10px] text-[var(--dgr-text-secondary)] mt-0.5">
                    {exp.platformName} | {exp.protocolName} v{exp.protocolVersion}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={cn(
                      "rounded-full px-2.5 py-0.5 text-[10px] font-medium capitalize",
                      EXP_STATUS_COLORS[exp.status]
                    )}
                  >
                    {exp.status}
                  </span>
                  {exp.benchlingSyncStatus === "synced" && (
                    <span className="rounded-full bg-green-100 px-2 py-0.5 text-[10px] font-medium text-green-700 dark:bg-green-900/30 dark:text-green-400">
                      Benchling
                    </span>
                  )}
                </div>
              </div>
              <div className="mt-2 flex gap-4 text-[10px] text-[var(--dgr-text-secondary)]">
                <span>Samples: {exp.sampleManifest.length}</span>
                <span>Est. Duration: {exp.estimatedDuration}</span>
                <span>Created: {formatDate(exp.createdAt)}</span>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function CreateExperimentForm({
  projectId,
  onComplete,
}: {
  projectId: string;
  onComplete: () => void;
}) {
  const { data: platforms } = usePlatforms();
  const createExperiment = useCreateExperiment();
  const validateProtocol = useValidateProtocol();

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [platformId, setPlatformId] = useState("");
  const [protocolName, setProtocolName] = useState("");
  const [protocolVersion, setProtocolVersion] = useState("1.0");
  const [plateFormat, setPlateFormat] = useState<"96" | "384">("96");

  // Simplified sample manifest
  const [sampleCount, setSampleCount] = useState(8);
  const [sampleType, setSampleType] = useState("genomic_dna");
  const [species, setSpecies] = useState("Homo sapiens");

  const selectedPlatform = platforms?.find((p) => p.id === platformId);

  const handleValidate = useCallback(() => {
    if (!selectedPlatform) return;
    validateProtocol.mutate({
      platformType: selectedPlatform.type,
      protocolJson: { name: protocolName, version: protocolVersion, steps: [] },
      plateFormat,
    });
  }, [selectedPlatform, protocolName, protocolVersion, plateFormat, validateProtocol]);

  const handleSubmit = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      const wells = Array.from({ length: sampleCount }, (_, i) => {
        const col = Math.floor(i / 8) + 1;
        const row = String.fromCharCode(65 + (i % 8));
        return {
          well: `${row}${col}`,
          sampleId: `SAMPLE-${String(i + 1).padStart(3, "0")}`,
          sampleName: `Sample ${i + 1}`,
          concentration: null,
          volume: null,
          metadata: {},
        };
      });

      const manifest = Array.from({ length: sampleCount }, (_, i) => ({
        sampleId: `SAMPLE-${String(i + 1).padStart(3, "0")}`,
        sampleName: `Sample ${i + 1}`,
        sampleType,
        species,
        concentration: 10.0,
        volume: 50.0,
        storageLocation: "Freezer A, Shelf 2",
        metadata: {},
      }));

      createExperiment.mutate(
        {
          projectId,
          name,
          description,
          platformId,
          protocolName,
          protocolVersion,
          protocolJson: { name: protocolName, version: protocolVersion, steps: [] },
          plateLayout: { plateFormat, wells },
          sampleManifest: manifest,
        },
        { onSuccess: onComplete }
      );
    },
    [
      projectId, name, description, platformId, protocolName, protocolVersion,
      plateFormat, sampleCount, sampleType, species, createExperiment, onComplete,
    ]
  );

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        Create Experiment
      </h3>
      <form onSubmit={handleSubmit} className="space-y-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Experiment Name
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              placeholder="CRISPR validation plate 1"
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
          </div>
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Description
            </label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={2}
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Platform
            </label>
            <select
              value={platformId}
              onChange={(e) => setPlatformId(e.target.value)}
              required
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            >
              <option value="">Select platform...</option>
              {platforms?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.type})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Plate Format
            </label>
            <select
              value={plateFormat}
              onChange={(e) => setPlateFormat(e.target.value as "96" | "384")}
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            >
              <option value="96">96-well</option>
              <option value="384">384-well</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Protocol Name
            </label>
            <div className="flex gap-2">
              <input
                type="text"
                value={protocolName}
                onChange={(e) => setProtocolName(e.target.value)}
                required
                placeholder="PCR amplification"
                className="flex-1 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
              <button
                type="button"
                onClick={handleValidate}
                disabled={!platformId || !protocolName || validateProtocol.isPending}
                className="rounded-lg bg-primary-700 px-3 py-2 text-xs font-medium text-white hover:bg-primary-600 disabled:opacity-50"
              >
                Validate
              </button>
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Protocol Version
            </label>
            <input
              type="text"
              value={protocolVersion}
              onChange={(e) => setProtocolVersion(e.target.value)}
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
          </div>
        </div>

        {validateProtocol.data && (
          <div
            className={cn(
              "rounded-lg p-3 text-xs",
              validateProtocol.data.valid
                ? "bg-green-50 text-green-700 dark:bg-green-900/20 dark:text-green-400"
                : "bg-red-50 text-red-700 dark:bg-red-900/20 dark:text-red-400"
            )}
          >
            <div className="flex items-center gap-2 mb-1">
              {validateProtocol.data.valid ? (
                <CheckCircle2 className="h-4 w-4" />
              ) : (
                <XCircle className="h-4 w-4" />
              )}
              <span className="font-medium">
                {validateProtocol.data.valid
                  ? "Protocol valid"
                  : "Protocol has issues"}
              </span>
            </div>
            <p>
              {validateProtocol.data.stepCount} steps |{" "}
              Est. {validateProtocol.data.estimatedDuration} |{" "}
              {validateProtocol.data.estimatedTipUsage} tips required
            </p>
            {validateProtocol.data.warnings.map((w, i) => (
              <p key={i} className="mt-0.5">Warning: {w}</p>
            ))}
          </div>
        )}

        {/* Sample configuration */}
        <div>
          <h4 className="text-xs font-semibold text-[var(--dgr-text-secondary)] uppercase tracking-wider mb-3">
            Sample Manifest
          </h4>
          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                Number of Samples
              </label>
              <input
                type="number"
                value={sampleCount}
                onChange={(e) => setSampleCount(Number(e.target.value))}
                min={1}
                max={plateFormat === "96" ? 96 : 384}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                Sample Type
              </label>
              <select
                value={sampleType}
                onChange={(e) => setSampleType(e.target.value)}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              >
                <option value="genomic_dna">Genomic DNA</option>
                <option value="cdna">cDNA</option>
                <option value="rna">RNA</option>
                <option value="protein">Protein</option>
                <option value="cell_lysate">Cell Lysate</option>
                <option value="plasmid">Plasmid</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                Species
              </label>
              <input
                type="text"
                value={species}
                onChange={(e) => setSpecies(e.target.value)}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
          </div>
        </div>

        {/* Plate layout preview */}
        <div>
          <h4 className="text-xs font-semibold text-[var(--dgr-text-secondary)] uppercase tracking-wider mb-3">
            Plate Layout Preview
          </h4>
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 overflow-x-auto">
            <div
              className="grid gap-0.5"
              style={{
                gridTemplateColumns: `auto repeat(${plateFormat === "96" ? 12 : 24}, 1fr)`,
              }}
            >
              {/* Column headers */}
              <div />
              {Array.from(
                { length: plateFormat === "96" ? 12 : 24 },
                (_, i) => (
                  <div
                    key={i}
                    className="text-center text-[8px] text-[var(--dgr-text-secondary)]"
                  >
                    {i + 1}
                  </div>
                )
              )}
              {/* Rows */}
              {Array.from(
                { length: plateFormat === "96" ? 8 : 16 },
                (_, rowIdx) => {
                  const rowLabel = String.fromCharCode(65 + rowIdx);
                  const cols = plateFormat === "96" ? 12 : 24;
                  return [
                    <div
                      key={`label-${rowIdx}`}
                      className="text-[8px] text-[var(--dgr-text-secondary)] flex items-center justify-center"
                    >
                      {rowLabel}
                    </div>,
                    ...Array.from({ length: cols }, (_, colIdx) => {
                      const wellIdx = colIdx * (plateFormat === "96" ? 8 : 16) + rowIdx;
                      const hasSample = wellIdx < sampleCount;
                      return (
                        <div
                          key={`${rowIdx}-${colIdx}`}
                          className={cn(
                            "h-3 w-3 rounded-full border",
                            hasSample
                              ? "bg-accent-500 border-accent-600"
                              : "bg-surface-100 border-surface-300 dark:bg-surface-800 dark:border-surface-600"
                          )}
                        />
                      );
                    }),
                  ];
                }
              )}
            </div>
          </div>
          <p className="mt-1 text-[10px] text-[var(--dgr-text-secondary)]">
            {sampleCount} samples in {plateFormat}-well format
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="submit"
            disabled={createExperiment.isPending}
            className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
          >
            {createExperiment.isPending && (
              <Loader2 className="h-4 w-4 animate-spin" />
            )}
            Create Experiment
          </button>
          {createExperiment.isError && (
            <span className="text-xs text-red-500">
              Failed to create experiment.
            </span>
          )}
        </div>
      </form>
    </div>
  );
}

function ExperimentDetail({ experimentId }: { experimentId: string }) {
  const { data: experiment, isLoading } = useExperiment(experimentId);
  const { data: timeline } = useExperimentStatus(experimentId);
  const { data: results } = useExperimentResults(experimentId);
  const submitExp = useSubmitExperiment();
  const cancelExp = useCancelExperiment();
  const syncBenchling = useSyncToBenchling();
  const linkAnalysis = useLinkAnalysis();
  const [analysisId, setAnalysisId] = useState("");

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading experiment..." />;
  }

  if (!experiment) {
    return (
      <EmptyState
        icon={FlaskConical}
        title="Experiment not found"
        description="The requested experiment could not be found."
      />
    );
  }

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
        <div className="flex items-start justify-between mb-4">
          <div>
            <h3 className="text-lg font-semibold text-[var(--dgr-text)]">
              {experiment.name}
            </h3>
            <p className="text-xs text-[var(--dgr-text-secondary)] mt-1">
              {experiment.description}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span
              className={cn(
                "rounded-full px-2.5 py-0.5 text-xs font-medium capitalize",
                EXP_STATUS_COLORS[experiment.status]
              )}
            >
              {experiment.status}
            </span>
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-4 mb-4">
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Platform
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              {experiment.platformName}
            </p>
          </div>
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Protocol
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              {experiment.protocolName} v{experiment.protocolVersion}
            </p>
          </div>
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Samples
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              {experiment.sampleManifest.length}
            </p>
          </div>
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Duration
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              {experiment.actualDuration || experiment.estimatedDuration}
            </p>
          </div>
        </div>

        {/* Actions */}
        <div className="flex items-center gap-2">
          {experiment.status === "draft" && (
            <button
              onClick={() => submitExp.mutate(experiment.id)}
              disabled={submitExp.isPending}
              className="flex items-center gap-1 rounded-lg bg-green-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-green-700 disabled:opacity-50"
            >
              {submitExp.isPending ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                <Send className="h-3 w-3" />
              )}
              Submit
            </button>
          )}
          {(experiment.status === "submitted" ||
            experiment.status === "queued" ||
            experiment.status === "running") && (
            <button
              onClick={() => cancelExp.mutate(experiment.id)}
              disabled={cancelExp.isPending}
              className="flex items-center gap-1 rounded-lg bg-red-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-red-700 disabled:opacity-50"
            >
              <XCircle className="h-3 w-3" />
              Cancel
            </button>
          )}
          <button
            onClick={() => syncBenchling.mutate(experiment.id)}
            disabled={syncBenchling.isPending}
            className="flex items-center gap-1 rounded-lg border border-[var(--dgr-border)] px-3 py-1.5 text-xs font-medium text-[var(--dgr-text)] hover:bg-surface-100 disabled:opacity-50 dark:hover:bg-surface-800"
          >
            {syncBenchling.isPending ? (
              <Loader2 className="h-3 w-3 animate-spin" />
            ) : (
              <RefreshCw className="h-3 w-3" />
            )}
            Sync to Benchling
          </button>
          {experiment.benchlingSyncStatus && (
            <span
              className={cn(
                "text-[10px]",
                experiment.benchlingSyncStatus === "synced"
                  ? "text-green-500"
                  : experiment.benchlingSyncStatus === "error"
                    ? "text-red-500"
                    : "text-yellow-500"
              )}
            >
              {experiment.benchlingSyncStatus}
            </span>
          )}
        </div>
      </div>

      {/* Timeline */}
      {timeline && timeline.events.length > 0 && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            <Clock className="inline h-4 w-4 mr-1.5" />
            Status Timeline
          </h3>
          <div className="space-y-2">
            {timeline.events.map((event, idx) => (
              <div key={idx} className="flex gap-3">
                <div className="flex flex-col items-center">
                  <div
                    className={cn(
                      "h-2.5 w-2.5 rounded-full shrink-0",
                      event.level === "error"
                        ? "bg-red-500"
                        : event.level === "warning"
                          ? "bg-yellow-500"
                          : "bg-green-500"
                    )}
                  />
                  {idx < timeline.events.length - 1 && (
                    <div className="w-px flex-1 bg-[var(--dgr-border)] mt-0.5" />
                  )}
                </div>
                <div className="flex-1 pb-3">
                  <p className="text-xs font-medium text-[var(--dgr-text)]">
                    {event.event}
                  </p>
                  <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                    {event.detail}
                  </p>
                  <p className="text-[9px] text-[var(--dgr-text-secondary)] mt-0.5">
                    {formatDate(event.timestamp)}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Results */}
      {results && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            Results
          </h3>

          <div className="flex items-center gap-3 mb-4">
            {results.qcPassed ? (
              <div className="flex items-center gap-1.5 rounded-full bg-green-100 px-3 py-1 text-xs font-medium text-green-700 dark:bg-green-900/30 dark:text-green-400">
                <CheckCircle2 className="h-3.5 w-3.5" />
                QC Passed
              </div>
            ) : (
              <div className="flex items-center gap-1.5 rounded-full bg-red-100 px-3 py-1 text-xs font-medium text-red-700 dark:bg-red-900/30 dark:text-red-400">
                <XCircle className="h-3.5 w-3.5" />
                QC Failed
              </div>
            )}
          </div>

          {/* QC Metrics */}
          <div className="mb-4">
            <p className="text-xs font-medium text-[var(--dgr-text)] mb-2">
              QC Metrics
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-[var(--dgr-border)]">
                    <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                      Metric
                    </th>
                    <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                      Value
                    </th>
                    <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                      Threshold
                    </th>
                    <th className="pb-1 text-center font-medium text-[var(--dgr-text-secondary)]">
                      Status
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {results.qcMetrics.map((qc) => (
                    <tr
                      key={qc.metric}
                      className="border-b border-[var(--dgr-border)] last:border-0"
                    >
                      <td className="py-1.5 pr-3 text-[var(--dgr-text)]">
                        {qc.metric}
                      </td>
                      <td className="py-1.5 pr-3 text-right text-[var(--dgr-text)]">
                        {qc.value.toFixed(2)}
                      </td>
                      <td className="py-1.5 pr-3 text-right text-[var(--dgr-text-secondary)]">
                        {qc.threshold.toFixed(2)}
                      </td>
                      <td className="py-1.5 text-center">
                        {qc.passed ? (
                          <CheckCircle2 className="inline h-3.5 w-3.5 text-green-500" />
                        ) : (
                          <XCircle className="inline h-3.5 w-3.5 text-red-500" />
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Sample Results */}
          {results.sampleResults.length > 0 && (
            <div>
              <p className="text-xs font-medium text-[var(--dgr-text)] mb-2">
                Sample Results
              </p>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[var(--dgr-border)]">
                      <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                        Sample
                      </th>
                      <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                        Status
                      </th>
                      {results.sampleResults[0] &&
                        Object.keys(results.sampleResults[0].measurements).map(
                          (key) => (
                            <th
                              key={key}
                              className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]"
                            >
                              {key}
                            </th>
                          )
                        )}
                    </tr>
                  </thead>
                  <tbody>
                    {results.sampleResults.slice(0, 20).map((sr) => (
                      <tr
                        key={sr.sampleId}
                        className="border-b border-[var(--dgr-border)] last:border-0"
                      >
                        <td className="py-1.5 pr-3 text-[var(--dgr-text)]">
                          {sr.sampleName}
                        </td>
                        <td className="py-1.5 pr-3">
                          <span
                            className={cn(
                              "rounded-full px-2 py-0.5 text-[10px] font-medium capitalize",
                              sr.status === "success"
                                ? "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400"
                                : sr.status === "failed"
                                  ? "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400"
                                  : "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400"
                            )}
                          >
                            {sr.status}
                          </span>
                        </td>
                        {Object.values(sr.measurements).map((val, idx) => (
                          <td
                            key={idx}
                            className="py-1.5 pr-3 text-right text-[var(--dgr-text)]"
                          >
                            {val.toFixed(2)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Link Analysis */}
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
        <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
          <Link2 className="inline h-4 w-4 mr-1.5" />
          Link Analysis
        </h3>
        {experiment.linkedAnalysisId ? (
          <p className="text-xs text-[var(--dgr-text)]">
            Linked to analysis:{" "}
            <span className="font-mono">{experiment.linkedAnalysisId}</span>
          </p>
        ) : (
          <div className="flex gap-2">
            <input
              type="text"
              value={analysisId}
              onChange={(e) => setAnalysisId(e.target.value)}
              placeholder="Analysis ID"
              className="flex-1 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
            <button
              onClick={() =>
                linkAnalysis.mutate({
                  experimentId: experiment.id,
                  analysisId,
                })
              }
              disabled={!analysisId || linkAnalysis.isPending}
              className="rounded-lg bg-primary-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-600 disabled:opacity-50"
            >
              Link
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
