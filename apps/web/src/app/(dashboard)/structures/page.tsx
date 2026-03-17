"use client";

import { useState, useCallback } from "react";
import {
  Box,
  Play,
  Loader2,
  AlertCircle,
  ChevronDown,
  Columns2,
  Clock,
  CheckCircle2,
  XCircle,
  Trash2,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  useStructurePredictions,
  useStructurePrediction,
  useSubmitPrediction,
  useDeletePrediction,
  MODEL_INFO,
  type StructurePredictionModel,
} from "@/lib/api/structures";
import { MolstarViewer } from "@/components/structure/MolstarViewer";
import { EmptyState } from "@/components/shared/EmptyState";

type ViewMode = "single" | "compare";

export default function StructuresPage() {
  const [sequences, setSequences] = useState("");
  const [ligands, setLigands] = useState("");
  const [selectedModel, setSelectedModel] =
    useState<StructurePredictionModel>("esmfold");
  const [showForm, setShowForm] = useState(false);
  const [selectedPredictionId, setSelectedPredictionId] = useState<
    string | null
  >(null);
  const [comparePredictionId, setComparePredictionId] = useState<
    string | null
  >(null);
  const [viewMode, setViewMode] = useState<ViewMode>("single");

  const { data: predictions, isLoading: listLoading } =
    useStructurePredictions();
  const { data: selectedPrediction } = useStructurePrediction(
    selectedPredictionId ?? ""
  );
  const { data: comparePrediction } = useStructurePrediction(
    comparePredictionId ?? ""
  );
  const submitPrediction = useSubmitPrediction();
  const deletePrediction = useDeletePrediction();

  const handleSubmit = useCallback(() => {
    const seqs = sequences
      .split(/[>\n]/)
      .map((s) => s.trim())
      .filter((s) => s.length > 0 && !/^[A-Z0-9_]+$/.test(s.substring(0, 1)) === false)
      .filter((s) => s.length > 0);

    // Simple parsing: split by newlines, ignore FASTA headers
    const parsedSequences: string[] = [];
    let current = "";
    for (const line of sequences.split("\n")) {
      const trimmed = line.trim();
      if (trimmed.startsWith(">")) {
        if (current) parsedSequences.push(current);
        current = "";
      } else {
        current += trimmed;
      }
    }
    if (current) parsedSequences.push(current);

    if (parsedSequences.length === 0) return;

    const ligandList = ligands
      .split("\n")
      .map((l) => l.trim())
      .filter((l) => l.length > 0);

    submitPrediction.mutate(
      {
        sequences: parsedSequences,
        ligands: ligandList.length > 0 ? ligandList : undefined,
        model: selectedModel,
      },
      {
        onSuccess: (result) => {
          setSelectedPredictionId(result.id);
          setShowForm(false);
          setSequences("");
          setLigands("");
        },
      }
    );
  }, [sequences, ligands, selectedModel, submitPrediction]);

  const handleDelete = useCallback(
    (id: string) => {
      deletePrediction.mutate(id, {
        onSuccess: () => {
          if (selectedPredictionId === id) setSelectedPredictionId(null);
          if (comparePredictionId === id) setComparePredictionId(null);
        },
      });
    },
    [deletePrediction, selectedPredictionId, comparePredictionId]
  );

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-[var(--dgr-text)]">
            Structure Prediction
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            Predict and visualize 3D protein structures using AI models
          </p>
        </div>
        <div className="flex items-center gap-2">
          {selectedPredictionId && (
            <button
              onClick={() =>
                setViewMode(viewMode === "single" ? "compare" : "single")
              }
              className={cn(
                "flex items-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium transition-colors",
                viewMode === "compare"
                  ? "border-accent-300 bg-accent-50 text-accent-700 dark:border-accent-700 dark:bg-accent-900/20 dark:text-accent-400"
                  : "border-[var(--dgr-border)] text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
              )}
            >
              <Columns2 className="h-4 w-4" />
              Compare
            </button>
          )}
          <button
            onClick={() => setShowForm(!showForm)}
            className="flex items-center gap-1.5 rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white hover:bg-primary-600"
          >
            <Play className="h-4 w-4" />
            New Prediction
          </button>
        </div>
      </div>

      {/* Input form */}
      {showForm && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6 space-y-5 animate-fade-in">
          <h2 className="text-sm font-semibold text-[var(--dgr-text)]">
            Submit Structure Prediction
          </h2>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--dgr-text)]">
              Protein Sequence(s)
            </label>
            <textarea
              value={sequences}
              onChange={(e) => setSequences(e.target.value)}
              placeholder={">Protein1\nMKTAYIAKQRQISFVKSHFSRQLE...\n\n>Protein2 (optional)\nMFSNLQRNVKSEFVKSYF..."}
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 font-mono text-sm text-[var(--dgr-text)] placeholder-surface-400 focus:border-accent-500 focus:outline-none focus:ring-1 focus:ring-accent-500"
              rows={6}
            />
            <p className="mt-1 text-[10px] text-[var(--dgr-text-secondary)]">
              Paste one or more protein sequences in FASTA or plain text format
            </p>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--dgr-text)]">
              Ligand SMILES (optional)
            </label>
            <textarea
              value={ligands}
              onChange={(e) => setLigands(e.target.value)}
              placeholder="CC(=O)Oc1ccccc1C(=O)O"
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-2 font-mono text-sm text-[var(--dgr-text)] placeholder-surface-400 focus:border-accent-500 focus:outline-none focus:ring-1 focus:ring-accent-500"
              rows={2}
            />
          </div>

          <div>
            <label className="mb-2 block text-xs font-medium text-[var(--dgr-text)]">
              Prediction Model
            </label>
            <div className="grid gap-3 sm:grid-cols-3">
              {(
                Object.entries(MODEL_INFO) as [
                  StructurePredictionModel,
                  (typeof MODEL_INFO)[StructurePredictionModel],
                ][]
              ).map(([model, info]) => (
                <button
                  key={model}
                  onClick={() => setSelectedModel(model)}
                  className={cn(
                    "rounded-lg border p-4 text-left transition-colors",
                    selectedModel === model
                      ? "border-accent-500 bg-accent-50/50 ring-1 ring-accent-500 dark:bg-accent-900/10"
                      : "border-[var(--dgr-border)] hover:border-surface-300 dark:hover:border-surface-600"
                  )}
                >
                  <div className="text-sm font-semibold text-[var(--dgr-text)]">
                    {info.label}
                  </div>
                  <p className="mt-1 text-[10px] leading-relaxed text-[var(--dgr-text-secondary)]">
                    {info.description}
                  </p>
                  <div className="mt-2 flex gap-3 text-[10px]">
                    <span className="text-[var(--dgr-text-secondary)]">
                      Speed:{" "}
                      <span className="font-medium text-[var(--dgr-text)]">
                        {info.speed}
                      </span>
                    </span>
                    <span className="text-[var(--dgr-text-secondary)]">
                      Accuracy:{" "}
                      <span className="font-medium text-[var(--dgr-text)]">
                        {info.accuracy}
                      </span>
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={handleSubmit}
              disabled={!sequences.trim() || submitPrediction.isPending}
              className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
            >
              {submitPrediction.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Play className="h-4 w-4" />
              )}
              Submit Prediction
            </button>
            <button
              onClick={() => setShowForm(false)}
              className="rounded-lg px-4 py-2.5 text-sm font-medium text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
            >
              Cancel
            </button>
          </div>

          {submitPrediction.isError && (
            <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
              <AlertCircle className="h-4 w-4 shrink-0" />
              Failed to submit prediction. Please try again.
            </div>
          )}
        </div>
      )}

      {/* Content area */}
      <div className="grid gap-6 lg:grid-cols-4">
        {/* Predictions list */}
        <div className="lg:col-span-1">
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4">
            <h3 className="mb-3 text-xs font-semibold text-[var(--dgr-text)]">
              Predictions
            </h3>
            {listLoading ? (
              <div className="flex items-center justify-center py-8">
                <Loader2 className="h-5 w-5 animate-spin text-accent-500" />
              </div>
            ) : !predictions || predictions.length === 0 ? (
              <p className="py-4 text-center text-xs text-[var(--dgr-text-secondary)]">
                No predictions yet
              </p>
            ) : (
              <div className="space-y-1.5">
                {predictions.map((pred) => (
                  <div
                    key={pred.id}
                    className={cn(
                      "group flex items-center justify-between rounded-lg px-3 py-2 text-xs transition-colors cursor-pointer",
                      selectedPredictionId === pred.id
                        ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                        : "text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
                    )}
                    onClick={() => setSelectedPredictionId(pred.id)}
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        {pred.status === "completed" && (
                          <CheckCircle2 className="h-3 w-3 shrink-0 text-green-500" />
                        )}
                        {pred.status === "running" && (
                          <Loader2 className="h-3 w-3 shrink-0 animate-spin text-accent-500" />
                        )}
                        {pred.status === "pending" && (
                          <Clock className="h-3 w-3 shrink-0 text-surface-400" />
                        )}
                        {pred.status === "failed" && (
                          <XCircle className="h-3 w-3 shrink-0 text-red-500" />
                        )}
                        <span className="truncate font-medium">
                          {MODEL_INFO[pred.model].label}
                        </span>
                      </div>
                      <div className="mt-0.5 flex items-center gap-2 text-[10px] text-[var(--dgr-text-secondary)]">
                        <span>
                          {pred.sequenceCount} seq
                          {pred.sequenceCount !== 1 ? "s" : ""}
                        </span>
                        <span>{formatDate(pred.createdAt)}</span>
                      </div>
                    </div>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDelete(pred.id);
                      }}
                      className="hidden shrink-0 rounded p-1 text-surface-400 hover:text-red-500 group-hover:block"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Viewer area */}
        <div className="lg:col-span-3">
          {selectedPrediction?.status === "completed" &&
          selectedPrediction.pdbData ? (
            <div className="space-y-6">
              {viewMode === "compare" ? (
                <div className="grid gap-4 lg:grid-cols-2">
                  <div>
                    <h4 className="mb-2 text-xs font-semibold text-[var(--dgr-text)]">
                      Structure A -{" "}
                      {MODEL_INFO[selectedPrediction.model].label}
                    </h4>
                    <MolstarViewer
                      pdbData={selectedPrediction.pdbData}
                      annotations={selectedPrediction.annotations}
                      plddt={selectedPrediction.plddt}
                      qualityMetrics={
                        selectedPrediction.qualityMetrics ?? undefined
                      }
                      modelInfo={{
                        model: MODEL_INFO[selectedPrediction.model].label,
                        confidence: selectedPrediction.confidence ?? 0,
                        sequenceLength:
                          selectedPrediction.sequences[0]?.length ?? 0,
                      }}
                    />
                  </div>
                  <div>
                    {comparePrediction?.status === "completed" &&
                    comparePrediction.pdbData ? (
                      <>
                        <h4 className="mb-2 text-xs font-semibold text-[var(--dgr-text)]">
                          Structure B -{" "}
                          {MODEL_INFO[comparePrediction.model].label}
                        </h4>
                        <MolstarViewer
                          pdbData={comparePrediction.pdbData}
                          annotations={comparePrediction.annotations}
                          plddt={comparePrediction.plddt}
                          qualityMetrics={
                            comparePrediction.qualityMetrics ?? undefined
                          }
                          modelInfo={{
                            model: MODEL_INFO[comparePrediction.model].label,
                            confidence: comparePrediction.confidence ?? 0,
                            sequenceLength:
                              comparePrediction.sequences[0]?.length ?? 0,
                          }}
                        />
                      </>
                    ) : (
                      <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--dgr-border)] py-20 text-center">
                        <Columns2 className="mb-2 h-8 w-8 text-surface-400" />
                        <p className="text-sm text-[var(--dgr-text-secondary)]">
                          Select another prediction from the list to compare
                        </p>
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                <MolstarViewer
                  pdbData={selectedPrediction.pdbData}
                  annotations={selectedPrediction.annotations}
                  plddt={selectedPrediction.plddt}
                  qualityMetrics={
                    selectedPrediction.qualityMetrics ?? undefined
                  }
                  modelInfo={{
                    model: MODEL_INFO[selectedPrediction.model].label,
                    confidence: selectedPrediction.confidence ?? 0,
                    sequenceLength:
                      selectedPrediction.sequences[0]?.length ?? 0,
                  }}
                />
              )}
            </div>
          ) : selectedPrediction?.status === "running" ||
            selectedPrediction?.status === "pending" ? (
            <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--dgr-border)] py-24 text-center">
              <Loader2 className="h-10 w-10 animate-spin text-accent-500" />
              <p className="mt-4 text-sm font-medium text-[var(--dgr-text)]">
                Prediction in progress...
              </p>
              <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                Using {MODEL_INFO[selectedPrediction.model].label}. This may
                take a few minutes.
              </p>
            </div>
          ) : selectedPrediction?.status === "failed" ? (
            <div className="flex flex-col items-center justify-center rounded-xl border border-red-200 bg-red-50 py-16 text-center dark:border-red-800 dark:bg-red-900/20">
              <XCircle className="h-10 w-10 text-red-500" />
              <p className="mt-4 text-sm font-medium text-red-700 dark:text-red-400">
                Prediction failed
              </p>
              <p className="mt-1 max-w-md text-xs text-red-600 dark:text-red-300">
                {selectedPrediction.errorMessage ??
                  "An unexpected error occurred during structure prediction."}
              </p>
            </div>
          ) : (
            <EmptyState
              icon={Box}
              title="No structure selected"
              description="Submit a new prediction or select one from the list to visualize."
              action={
                !showForm
                  ? {
                      label: "New Prediction",
                      onClick: () => setShowForm(true),
                    }
                  : undefined
              }
            />
          )}
        </div>
      </div>
    </div>
  );
}
