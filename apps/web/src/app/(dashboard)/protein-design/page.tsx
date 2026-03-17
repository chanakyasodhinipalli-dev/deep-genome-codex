"use client";

import { useState, useCallback } from "react";
import {
  Sparkles,
  Plus,
  Loader2,
  AlertCircle,
  CheckCircle2,
  XCircle,
  Clock,
  ChevronRight,
  X,
  Check,
  FlaskConical,
  Target,
  Dna,
  SlidersHorizontal,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  useDesignJobs,
  useDesignJob,
  useCreateDesignJob,
  useValidateCandidates,
  useSelectCandidates,
  DESIGN_TYPE_INFO,
  type DesignType,
  type DesignJobStatus,
  type TargetProperties,
  type DesignConstraints,
} from "@/lib/api/protein-design";
import { EmptyState } from "@/components/shared/EmptyState";
import { LoadingScreen } from "@/components/shared/LoadingScreen";

const STATUS_DISPLAY: Record<
  DesignJobStatus,
  { icon: typeof CheckCircle2; color: string; label: string }
> = {
  pending: { icon: Clock, color: "text-yellow-500", label: "Pending" },
  running: { icon: Loader2, color: "text-accent-500", label: "Running" },
  completed: {
    icon: CheckCircle2,
    color: "text-green-500",
    label: "Completed",
  },
  failed: { icon: XCircle, color: "text-red-500", label: "Failed" },
};

export default function ProteinDesignPage() {
  const { data: jobs, isLoading } = useDesignJobs();
  const createJob = useCreateDesignJob();
  const validateCandidates = useValidateCandidates();
  const selectCandidates = useSelectCandidates();

  const [showForm, setShowForm] = useState(false);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [templateSequence, setTemplateSequence] = useState("");
  const [designType, setDesignType] = useState<DesignType>("directed_evolution");
  const [numCandidates, setNumCandidates] = useState(10);
  const [targetProps, setTargetProps] = useState<TargetProperties>({
    stability: 0.8,
    bindingAffinity: 0.7,
    solubility: 0.8,
    expressionLevel: 0.6,
  });
  const [constraints, setConstraints] = useState<DesignConstraints>({
    minLength: 50,
    maxLength: 500,
    conservedRegions: [],
    disallowedAminoAcids: [],
  });
  const [conservedInput, setConservedInput] = useState("");

  const { data: selectedJob } = useDesignJob(selectedJobId ?? "");

  const handleSubmit = useCallback(() => {
    if (!templateSequence.trim()) return;

    const parsedConserved = conservedInput
      .split("\n")
      .filter((line) => line.trim())
      .map((line) => {
        const parts = line.split(",").map((s) => s.trim());
        return {
          start: parseInt(parts[0]) || 0,
          end: parseInt(parts[1]) || 0,
          sequence: parts[2] || "",
        };
      })
      .filter((r) => r.start > 0 && r.end > 0);

    createJob.mutate(
      {
        templateSequence: templateSequence.replace(/\s+/g, ""),
        designType,
        targetProperties: targetProps,
        constraints: { ...constraints, conservedRegions: parsedConserved },
        numCandidates,
      },
      {
        onSuccess: (result) => {
          setSelectedJobId(result.id);
          setShowForm(false);
          setTemplateSequence("");
          setConservedInput("");
        },
      }
    );
  }, [
    templateSequence,
    designType,
    targetProps,
    constraints,
    numCandidates,
    conservedInput,
    createJob,
  ]);

  const handleValidate = useCallback(
    (candidateIds: string[]) => {
      if (!selectedJobId) return;
      validateCandidates.mutate({ jobId: selectedJobId, candidateIds });
    },
    [selectedJobId, validateCandidates]
  );

  const handleSelect = useCallback(
    (candidateIds: string[], selected: boolean) => {
      if (!selectedJobId) return;
      selectCandidates.mutate({ jobId: selectedJobId, candidateIds, selected });
    },
    [selectedJobId, selectCandidates]
  );

  if (isLoading) {
    return (
      <LoadingScreen fullPage={false} message="Loading design jobs..." />
    );
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
            Protein Design
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            AI-driven protein sequence design and optimization.
          </p>
        </div>
        <button
          onClick={() => setShowForm(!showForm)}
          className="flex items-center gap-2 rounded-lg bg-primary-700 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-primary-600"
        >
          <Plus className="h-4 w-4" />
          New Design Job
        </button>
      </div>

      {/* Design form */}
      {showForm && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6 space-y-5 animate-fade-in">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[var(--dgr-text)]">
              Create Design Job
            </h2>
            <button
              onClick={() => setShowForm(false)}
              className="rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 dark:hover:bg-surface-800"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {/* Template sequence */}
          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--dgr-text)]">
              <Dna className="inline h-3.5 w-3.5 mr-1" />
              Template Sequence
            </label>
            <textarea
              value={templateSequence}
              onChange={(e) => setTemplateSequence(e.target.value)}
              placeholder="MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQAPILSRVGDGTQDNLSGAEKAVQVKVKALPDAQFEVVHSLAKWKRQQIA..."
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 font-mono text-sm text-[var(--dgr-text)] placeholder-surface-400 focus:border-accent-500 focus:outline-none focus:ring-1 focus:ring-accent-500"
              rows={4}
            />
            <p className="mt-1 text-[10px] text-[var(--dgr-text-secondary)]">
              Paste the amino acid sequence to use as a starting template.
            </p>
          </div>

          {/* Design type */}
          <div>
            <label className="mb-2 block text-xs font-medium text-[var(--dgr-text)]">
              Design Strategy
            </label>
            <div className="grid gap-3 sm:grid-cols-2">
              {(
                Object.entries(DESIGN_TYPE_INFO) as [
                  DesignType,
                  (typeof DESIGN_TYPE_INFO)[DesignType],
                ][]
              ).map(([type, info]) => (
                <button
                  key={type}
                  onClick={() => setDesignType(type)}
                  className={cn(
                    "rounded-lg border p-4 text-left transition-colors",
                    designType === type
                      ? "border-accent-500 bg-accent-50/50 ring-1 ring-accent-500 dark:bg-accent-900/10"
                      : "border-[var(--dgr-border)] hover:border-surface-300 dark:hover:border-surface-600"
                  )}
                >
                  <span className="text-sm font-semibold text-[var(--dgr-text)]">
                    {info.label}
                  </span>
                  <p className="mt-1 text-[10px] leading-relaxed text-[var(--dgr-text-secondary)]">
                    {info.description}
                  </p>
                </button>
              ))}
            </div>
          </div>

          {/* Target properties */}
          <div>
            <label className="mb-2 block text-xs font-medium text-[var(--dgr-text)]">
              <Target className="inline h-3.5 w-3.5 mr-1" />
              Target Properties
            </label>
            <div className="grid gap-4 sm:grid-cols-2">
              {(
                [
                  ["stability", "Stability"],
                  ["bindingAffinity", "Binding Affinity"],
                  ["solubility", "Solubility"],
                  ["expressionLevel", "Expression Level"],
                ] as const
              ).map(([key, label]) => (
                <div key={key}>
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-[10px] font-medium text-[var(--dgr-text)]">
                      {label}
                    </span>
                    <span className="text-[10px] text-[var(--dgr-text-secondary)]">
                      {(targetProps[key] * 100).toFixed(0)}%
                    </span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="1"
                    step="0.05"
                    value={targetProps[key]}
                    onChange={(e) =>
                      setTargetProps((prev) => ({
                        ...prev,
                        [key]: parseFloat(e.target.value),
                      }))
                    }
                    className="w-full h-1.5 rounded-full appearance-none bg-surface-200 dark:bg-surface-700 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:h-3.5 [&::-webkit-slider-thumb]:w-3.5 [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-accent-500"
                  />
                </div>
              ))}
            </div>
          </div>

          {/* Constraints */}
          <div>
            <label className="mb-2 block text-xs font-medium text-[var(--dgr-text)]">
              <SlidersHorizontal className="inline h-3.5 w-3.5 mr-1" />
              Constraints
            </label>
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-[10px] font-medium text-[var(--dgr-text)]">
                  Min Length
                </label>
                <input
                  type="number"
                  value={constraints.minLength}
                  onChange={(e) =>
                    setConstraints((prev) => ({
                      ...prev,
                      minLength: parseInt(e.target.value) || 0,
                    }))
                  }
                  className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                />
              </div>
              <div>
                <label className="mb-1 block text-[10px] font-medium text-[var(--dgr-text)]">
                  Max Length
                </label>
                <input
                  type="number"
                  value={constraints.maxLength}
                  onChange={(e) =>
                    setConstraints((prev) => ({
                      ...prev,
                      maxLength: parseInt(e.target.value) || 0,
                    }))
                  }
                  className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                />
              </div>
              <div>
                <label className="mb-1 block text-[10px] font-medium text-[var(--dgr-text)]">
                  Candidates
                </label>
                <input
                  type="number"
                  min="1"
                  max="100"
                  value={numCandidates}
                  onChange={(e) =>
                    setNumCandidates(parseInt(e.target.value) || 10)
                  }
                  className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                />
              </div>
            </div>
            <div className="mt-3">
              <label className="mb-1 block text-[10px] font-medium text-[var(--dgr-text)]">
                Conserved Regions (start, end, sequence per line)
              </label>
              <textarea
                value={conservedInput}
                onChange={(e) => setConservedInput(e.target.value)}
                placeholder={"10, 25, MKTA\n50, 65, QRQI"}
                rows={2}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 font-mono text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={handleSubmit}
              disabled={!templateSequence.trim() || createJob.isPending}
              className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
            >
              {createJob.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="h-4 w-4" />
              )}
              Generate Candidates
            </button>
            <button
              onClick={() => setShowForm(false)}
              className="rounded-lg px-4 py-2.5 text-sm font-medium text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
            >
              Cancel
            </button>
          </div>

          {createJob.isError && (
            <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
              <AlertCircle className="h-4 w-4 shrink-0" />
              Failed to create design job. Please try again.
            </div>
          )}
        </div>
      )}

      {/* Main content */}
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Jobs list */}
        <div className="lg:col-span-1">
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4">
            <h3 className="mb-3 text-xs font-semibold text-[var(--dgr-text)]">
              Design Jobs
            </h3>
            {!jobs || jobs.length === 0 ? (
              <EmptyState
                icon={Sparkles}
                title="No design jobs"
                description="Create a protein design job to generate optimized sequences."
                className="py-8"
                action={{
                  label: "New Design",
                  onClick: () => setShowForm(true),
                }}
              />
            ) : (
              <div className="space-y-1.5 max-h-[600px] overflow-y-auto scrollbar-thin">
                {jobs.map((job) => {
                  const statusCfg = STATUS_DISPLAY[job.status];
                  const StatusIcon = statusCfg.icon;
                  return (
                    <button
                      key={job.id}
                      onClick={() => setSelectedJobId(job.id)}
                      className={cn(
                        "w-full flex items-center justify-between rounded-lg px-3 py-2.5 text-left text-xs transition-colors",
                        selectedJobId === job.id
                          ? "bg-accent-100 dark:bg-accent-900/30"
                          : "hover:bg-surface-100 dark:hover:bg-surface-800"
                      )}
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5">
                          <StatusIcon
                            className={cn(
                              "h-3.5 w-3.5 shrink-0",
                              statusCfg.color,
                              job.status === "running" && "animate-spin"
                            )}
                          />
                          <span className="truncate font-medium text-[var(--dgr-text)]">
                            {DESIGN_TYPE_INFO[job.designType].label}
                          </span>
                        </div>
                        <div className="mt-0.5 flex items-center gap-2 text-[10px] text-[var(--dgr-text-secondary)]">
                          <span>{job.candidateCount} candidates</span>
                          <span>{job.selectedCount} selected</span>
                          <span>{formatDate(job.createdAt)}</span>
                        </div>
                      </div>
                      <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[var(--dgr-text-secondary)]" />
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Job detail */}
        <div className="lg:col-span-2">
          {selectedJob ? (
            <div className="space-y-4 animate-fade-in">
              {/* Header */}
              <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-base font-semibold text-[var(--dgr-text)]">
                    {DESIGN_TYPE_INFO[selectedJob.designType].label}
                  </h3>
                  {(() => {
                    const s = STATUS_DISPLAY[selectedJob.status];
                    const Icon = s.icon;
                    return (
                      <span
                        className={cn(
                          "flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium",
                          selectedJob.status === "completed" &&
                            "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
                          selectedJob.status === "failed" &&
                            "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
                          selectedJob.status === "running" &&
                            "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400",
                          selectedJob.status === "pending" &&
                            "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400"
                        )}
                      >
                        <Icon
                          className={cn(
                            "h-3.5 w-3.5",
                            selectedJob.status === "running" && "animate-spin"
                          )}
                        />
                        {s.label}
                      </span>
                    );
                  })()}
                </div>

                {/* Template info */}
                <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
                  <p className="text-[10px] font-medium text-[var(--dgr-text-secondary)] mb-1">
                    Template Sequence ({selectedJob.templateSequence.length} aa)
                  </p>
                  <p className="font-mono text-[10px] text-[var(--dgr-text)] break-all line-clamp-2">
                    {selectedJob.templateSequence}
                  </p>
                </div>

                {/* Target props summary */}
                <div className="mt-3 grid grid-cols-4 gap-2">
                  {(
                    [
                      ["stability", "Stability"],
                      ["bindingAffinity", "Binding"],
                      ["solubility", "Solubility"],
                      ["expressionLevel", "Expression"],
                    ] as const
                  ).map(([key, label]) => (
                    <div
                      key={key}
                      className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-2 text-center"
                    >
                      <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                        {label}
                      </p>
                      <p className="text-sm font-semibold text-[var(--dgr-text)]">
                        {(selectedJob.targetProperties[key] * 100).toFixed(0)}%
                      </p>
                    </div>
                  ))}
                </div>

                {selectedJob.errorMessage && (
                  <div className="mt-3 flex items-start gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
                    <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                    <p>{selectedJob.errorMessage}</p>
                  </div>
                )}
              </div>

              {/* Running state */}
              {(selectedJob.status === "running" ||
                selectedJob.status === "pending") && (
                <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--dgr-border)] py-16 text-center">
                  <Loader2 className="h-10 w-10 animate-spin text-accent-500" />
                  <p className="mt-4 text-sm font-medium text-[var(--dgr-text)]">
                    Generating candidates...
                  </p>
                  <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                    AI is designing {selectedJob.numCandidatesRequested}{" "}
                    candidate sequences.
                  </p>
                </div>
              )}

              {/* Candidates table */}
              {selectedJob.status === "completed" &&
                selectedJob.candidates.length > 0 && (
                  <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
                    <div className="flex items-center justify-between mb-3">
                      <h3 className="text-xs font-semibold text-[var(--dgr-text)]">
                        Candidates ({selectedJob.candidates.length})
                      </h3>
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() =>
                            handleValidate(
                              selectedJob.candidates
                                .filter(
                                  (c) =>
                                    c.validationStatus === "pending" ||
                                    c.validationStatus === "not_validated"
                                )
                                .map((c) => c.id)
                            )
                          }
                          disabled={validateCandidates.isPending}
                          className="flex items-center gap-1 rounded-lg border border-[var(--dgr-border)] px-3 py-1.5 text-xs font-medium text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800 disabled:opacity-50"
                        >
                          {validateCandidates.isPending ? (
                            <Loader2 className="h-3 w-3 animate-spin" />
                          ) : (
                            <FlaskConical className="h-3 w-3" />
                          )}
                          Validate All
                        </button>
                      </div>
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full text-xs">
                        <thead>
                          <tr className="border-b border-[var(--dgr-border)]">
                            <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                              Rank
                            </th>
                            <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                              Sequence
                            </th>
                            <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                              Length
                            </th>
                            <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                              Score
                            </th>
                            <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                              Stability
                            </th>
                            <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                              Binding
                            </th>
                            <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                              Solubility
                            </th>
                            <th className="pb-2 pr-3 text-center font-medium text-[var(--dgr-text-secondary)]">
                              Validation
                            </th>
                            <th className="pb-2 text-center font-medium text-[var(--dgr-text-secondary)]">
                              Select
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {selectedJob.candidates.map((candidate) => (
                            <tr
                              key={candidate.id}
                              className={cn(
                                "border-b border-[var(--dgr-border)] last:border-0",
                                candidate.selected &&
                                  "bg-accent-50/30 dark:bg-accent-900/10"
                              )}
                            >
                              <td className="py-2.5 pr-3 font-medium text-[var(--dgr-text)]">
                                #{candidate.rank}
                              </td>
                              <td className="py-2.5 pr-3">
                                <span className="font-mono text-[10px] text-[var(--dgr-text)] block max-w-[200px] truncate">
                                  {candidate.sequence}
                                </span>
                              </td>
                              <td className="py-2.5 pr-3 text-right text-[var(--dgr-text-secondary)]">
                                {candidate.length}
                              </td>
                              <td className="py-2.5 pr-3 text-right">
                                <span className="font-semibold text-[var(--dgr-text)]">
                                  {candidate.overallScore.toFixed(2)}
                                </span>
                              </td>
                              <td className="py-2.5 pr-3 text-right text-[var(--dgr-text-secondary)]">
                                {candidate.stabilityScore.toFixed(2)}
                              </td>
                              <td className="py-2.5 pr-3 text-right text-[var(--dgr-text-secondary)]">
                                {candidate.bindingAffinityScore.toFixed(2)}
                              </td>
                              <td className="py-2.5 pr-3 text-right text-[var(--dgr-text-secondary)]">
                                {candidate.solubilityScore.toFixed(2)}
                              </td>
                              <td className="py-2.5 pr-3 text-center">
                                {candidate.validationStatus === "passed" && (
                                  <span className="inline-flex items-center gap-1 rounded-full bg-green-100 px-2 py-0.5 text-[10px] text-green-700 dark:bg-green-900/30 dark:text-green-400">
                                    <CheckCircle2 className="h-3 w-3" />
                                    Passed
                                  </span>
                                )}
                                {candidate.validationStatus === "failed" && (
                                  <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2 py-0.5 text-[10px] text-red-700 dark:bg-red-900/30 dark:text-red-400">
                                    <XCircle className="h-3 w-3" />
                                    Failed
                                  </span>
                                )}
                                {candidate.validationStatus === "pending" && (
                                  <span className="inline-flex items-center gap-1 rounded-full bg-yellow-100 px-2 py-0.5 text-[10px] text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400">
                                    <Clock className="h-3 w-3" />
                                    Pending
                                  </span>
                                )}
                                {candidate.validationStatus ===
                                  "not_validated" && (
                                  <span className="text-[10px] text-[var(--dgr-text-secondary)]">
                                    --
                                  </span>
                                )}
                              </td>
                              <td className="py-2.5 text-center">
                                <button
                                  onClick={() =>
                                    handleSelect(
                                      [candidate.id],
                                      !candidate.selected
                                    )
                                  }
                                  disabled={selectCandidates.isPending}
                                  className={cn(
                                    "inline-flex h-6 w-6 items-center justify-center rounded-md border transition-colors",
                                    candidate.selected
                                      ? "border-accent-500 bg-accent-500 text-white"
                                      : "border-[var(--dgr-border)] text-transparent hover:border-accent-300"
                                  )}
                                >
                                  <Check className="h-3.5 w-3.5" />
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

              {/* Validation results */}
              {selectedJob.validationResults.length > 0 && (
                <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
                  <h3 className="mb-3 text-xs font-semibold text-[var(--dgr-text)]">
                    Validation Results
                  </h3>
                  <div className="space-y-2">
                    {selectedJob.validationResults.map((result) => {
                      const candidate = selectedJob.candidates.find(
                        (c) => c.id === result.candidateId
                      );
                      return (
                        <div
                          key={result.candidateId}
                          className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3"
                        >
                          <div className="flex items-center justify-between mb-2">
                            <span className="text-xs font-medium text-[var(--dgr-text)]">
                              Candidate #{candidate?.rank ?? "?"}
                            </span>
                            {result.overallPassed ? (
                              <span className="flex items-center gap-1 text-[10px] text-green-600 dark:text-green-400">
                                <CheckCircle2 className="h-3 w-3" />
                                All checks passed
                              </span>
                            ) : (
                              <span className="flex items-center gap-1 text-[10px] text-red-600 dark:text-red-400">
                                <XCircle className="h-3 w-3" />
                                Some checks failed
                              </span>
                            )}
                          </div>
                          <div className="grid grid-cols-4 gap-2">
                            {(
                              [
                                ["stabilityCheck", "Stability"],
                                ["solubilityCheck", "Solubility"],
                                ["aggregationCheck", "Aggregation"],
                                ["immunogenicityCheck", "Immunogenicity"],
                              ] as const
                            ).map(([key, label]) => (
                              <div
                                key={key}
                                className={cn(
                                  "rounded p-2 text-center text-[10px]",
                                  result[key].passed
                                    ? "bg-green-50 dark:bg-green-900/10"
                                    : "bg-red-50 dark:bg-red-900/10"
                                )}
                              >
                                <p className="font-medium text-[var(--dgr-text)]">
                                  {label}
                                </p>
                                <p
                                  className={
                                    result[key].passed
                                      ? "text-green-600 dark:text-green-400"
                                      : "text-red-600 dark:text-red-400"
                                  }
                                >
                                  {result[key].score.toFixed(2)}
                                </p>
                              </div>
                            ))}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <EmptyState
              icon={Sparkles}
              title="No job selected"
              description="Create a new design job or select one from the list to view candidates."
              action={
                !showForm
                  ? {
                      label: "New Design",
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
