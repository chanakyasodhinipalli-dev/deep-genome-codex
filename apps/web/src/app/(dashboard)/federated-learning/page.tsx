"use client";

import { useState, useCallback } from "react";
import {
  Network,
  Loader2,
  AlertCircle,
  CheckCircle2,
  Play,
  XCircle,
  Plus,
  Users,
  Shield,
  Download,
  ArrowLeft,
  Clock,
  Zap,
  TrendingDown,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  useFLJobs,
  useFLJob,
  useCreateFLJob,
  useStartFLJob,
  useCancelFLJob,
  useFLParticipants,
  useEnrollParticipant,
  useWithdrawParticipant,
  usePrivacyBudget,
  useRoundHistory,
  useFLMetricsSummary,
  useGlobalModel,
  type FLJobStatus,
  type FLJobFilters,
  type AggregationStrategy,
} from "@/lib/api/federated-learning";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";

const JOB_STATUS_COLORS: Record<FLJobStatus, string> = {
  created:
    "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400",
  recruiting:
    "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
  training:
    "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400",
  aggregating:
    "bg-indigo-100 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-400",
  completed:
    "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
  failed: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
  cancelled:
    "bg-surface-100 text-surface-500 dark:bg-surface-800 dark:text-surface-500",
};

type ViewMode = "list" | "detail" | "create";

export default function FederatedLearningPage() {
  const [view, setView] = useState<ViewMode>("list");
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [filters, setFilters] = useState<FLJobFilters>({});

  const openDetail = useCallback((jobId: string) => {
    setSelectedJobId(jobId);
    setView("detail");
  }, []);

  const goBack = useCallback(() => {
    setView("list");
    setSelectedJobId(null);
  }, []);

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          {view !== "list" && (
            <button
              onClick={goBack}
              className="flex items-center gap-1 text-xs text-accent-500 hover:text-accent-400 mb-2"
            >
              <ArrowLeft className="h-3 w-3" />
              Back to Jobs
            </button>
          )}
          <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
            Federated Learning
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            Train models across distributed datasets while preserving data
            privacy.
          </p>
        </div>
        {view === "list" && (
          <button
            onClick={() => setView("create")}
            className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-4 py-2 text-sm font-medium text-white hover:bg-accent-700"
          >
            <Plus className="h-4 w-4" />
            New Job
          </button>
        )}
      </div>

      {view === "list" && (
        <JobsList filters={filters} setFilters={setFilters} onSelect={openDetail} />
      )}
      {view === "create" && <CreateJobForm onComplete={goBack} />}
      {view === "detail" && selectedJobId && (
        <JobDetail jobId={selectedJobId} />
      )}
    </div>
  );
}

function JobsList({
  filters,
  setFilters,
  onSelect,
}: {
  filters: FLJobFilters;
  setFilters: React.Dispatch<React.SetStateAction<FLJobFilters>>;
  onSelect: (id: string) => void;
}) {
  const { data: jobs, isLoading } = useFLJobs(filters);

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading jobs..." />;
  }

  if (!jobs || jobs.length === 0) {
    return (
      <EmptyState
        icon={Network}
        title="No federated learning jobs"
        description="Create a federated learning job to get started."
      />
    );
  }

  return (
    <div>
      <div className="flex gap-3 mb-4">
        <select
          value={filters.status || ""}
          onChange={(e) =>
            setFilters((f) => ({
              ...f,
              status: (e.target.value as FLJobStatus) || undefined,
            }))
          }
          className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
        >
          <option value="">All Statuses</option>
          <option value="created">Created</option>
          <option value="recruiting">Recruiting</option>
          <option value="training">Training</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
          <option value="cancelled">Cancelled</option>
        </select>
      </div>

      <div className="space-y-3">
        {jobs.map((job) => {
          const roundPct =
            job.totalRounds > 0
              ? Math.round((job.currentRound / job.totalRounds) * 100)
              : 0;
          return (
            <button
              key={job.id}
              onClick={() => onSelect(job.id)}
              className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4 text-left hover:border-accent-500/50 transition-colors"
            >
              <div className="flex items-start justify-between">
                <div>
                  <h4 className="text-sm font-semibold text-[var(--dgr-text)]">
                    {job.name}
                  </h4>
                  <p className="text-[10px] text-[var(--dgr-text-secondary)] mt-0.5">
                    {job.modelType} | {job.aggregationStrategy.toUpperCase()} |{" "}
                    {job.privacyMechanism.replace("_", " ")}
                  </p>
                </div>
                <span
                  className={cn(
                    "rounded-full px-2.5 py-0.5 text-[10px] font-medium capitalize",
                    JOB_STATUS_COLORS[job.status]
                  )}
                >
                  {job.status}
                </span>
              </div>
              <div className="mt-3 grid gap-3 grid-cols-4">
                <div>
                  <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                    Participants
                  </p>
                  <p className="text-xs font-medium text-[var(--dgr-text)]">
                    {job.participantCount} / {job.maxParticipants}
                  </p>
                </div>
                <div>
                  <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                    Round
                  </p>
                  <p className="text-xs font-medium text-[var(--dgr-text)]">
                    {job.currentRound} / {job.totalRounds}
                  </p>
                </div>
                <div className="col-span-2">
                  <p className="text-[10px] text-[var(--dgr-text-secondary)] mb-1">
                    Progress
                  </p>
                  <div className="h-2 w-full rounded-full bg-surface-200 dark:bg-surface-700">
                    <div
                      className={cn(
                        "h-2 rounded-full transition-all",
                        job.status === "completed"
                          ? "bg-green-500"
                          : job.status === "failed"
                            ? "bg-red-500"
                            : "bg-accent-500"
                      )}
                      style={{ width: `${roundPct}%` }}
                    />
                  </div>
                </div>
              </div>
              <p className="mt-2 text-[10px] text-[var(--dgr-text-secondary)]">
                Created {formatDate(job.createdAt)}
                {job.startedAt && ` | Started ${formatDate(job.startedAt)}`}
              </p>
            </button>
          );
        })}
      </div>
    </div>
  );
}

function CreateJobForm({ onComplete }: { onComplete: () => void }) {
  const createJob = useCreateFLJob();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [projectId, setProjectId] = useState("");
  const [modelType, setModelType] = useState("protein_classifier");
  const [modelArchitecture, setModelArchitecture] = useState("esm2_650m");
  const [aggregation, setAggregation] = useState<AggregationStrategy>("fedavg");
  const [totalRounds, setTotalRounds] = useState(50);
  const [minParticipants, setMinParticipants] = useState(3);
  const [maxParticipants, setMaxParticipants] = useState(10);
  const [privacy, setPrivacy] = useState<"dp" | "secure_aggregation" | "both" | "none">("dp");
  const [epsilon, setEpsilon] = useState(8.0);
  const [delta, setDelta] = useState(0.00001);
  const [clipNorm, setClipNorm] = useState(1.0);
  const [noiseSigma, setNoiseSigma] = useState(0.01);
  const [lr, setLr] = useState(0.001);
  const [batchSize, setBatchSize] = useState(32);
  const [localEpochs, setLocalEpochs] = useState(5);
  const [convergence, setConvergence] = useState(0.001);

  const handleSubmit = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      createJob.mutate(
        {
          name,
          description,
          projectId,
          modelType,
          modelArchitecture,
          aggregationStrategy: aggregation,
          totalRounds,
          minParticipants,
          maxParticipants,
          privacyMechanism: privacy,
          epsilonBudget: epsilon,
          deltaBudget: delta,
          clipNorm,
          noiseSigma,
          learningRate: lr,
          batchSize,
          localEpochs,
          convergenceThreshold: convergence,
        },
        { onSuccess: onComplete }
      );
    },
    [
      name, description, projectId, modelType, modelArchitecture, aggregation,
      totalRounds, minParticipants, maxParticipants, privacy, epsilon, delta,
      clipNorm, noiseSigma, lr, batchSize, localEpochs, convergence,
      createJob, onComplete,
    ]
  );

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        Create Federated Learning Job
      </h3>
      <form onSubmit={handleSubmit} className="space-y-5">
        {/* Basic info */}
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Job Name
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              placeholder="Cross-institutional protein stability prediction"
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
              Project ID
            </label>
            <input
              type="text"
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
              required
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Model Type
            </label>
            <select
              value={modelType}
              onChange={(e) => setModelType(e.target.value)}
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            >
              <option value="protein_classifier">Protein Classifier</option>
              <option value="variant_effect">Variant Effect Predictor</option>
              <option value="drug_response">Drug Response Predictor</option>
              <option value="gene_expression">Gene Expression Model</option>
              <option value="custom">Custom</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Model Architecture
            </label>
            <select
              value={modelArchitecture}
              onChange={(e) => setModelArchitecture(e.target.value)}
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            >
              <option value="esm2_650m">ESM-2 650M</option>
              <option value="dnabert2">DNABERT-2</option>
              <option value="scbert">scBERT</option>
              <option value="protgpt2">ProtGPT2</option>
              <option value="custom_mlp">Custom MLP</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Aggregation Strategy
            </label>
            <select
              value={aggregation}
              onChange={(e) => setAggregation(e.target.value as AggregationStrategy)}
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            >
              <option value="fedavg">FedAvg</option>
              <option value="fedprox">FedProx</option>
              <option value="scaffold">SCAFFOLD</option>
              <option value="fedadam">FedAdam</option>
              <option value="fedyogi">FedYogi</option>
            </select>
          </div>
        </div>

        {/* Training params */}
        <div>
          <h4 className="text-xs font-semibold text-[var(--dgr-text-secondary)] uppercase tracking-wider mb-3">
            Training Parameters
          </h4>
          <div className="grid gap-4 sm:grid-cols-4">
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                Total Rounds
              </label>
              <input
                type="number"
                value={totalRounds}
                onChange={(e) => setTotalRounds(Number(e.target.value))}
                min={1}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                Min Participants
              </label>
              <input
                type="number"
                value={minParticipants}
                onChange={(e) => setMinParticipants(Number(e.target.value))}
                min={2}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                Max Participants
              </label>
              <input
                type="number"
                value={maxParticipants}
                onChange={(e) => setMaxParticipants(Number(e.target.value))}
                min={2}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                Convergence Threshold
              </label>
              <input
                type="number"
                value={convergence}
                onChange={(e) => setConvergence(Number(e.target.value))}
                step={0.0001}
                min={0}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                Learning Rate
              </label>
              <input
                type="number"
                value={lr}
                onChange={(e) => setLr(Number(e.target.value))}
                step={0.0001}
                min={0}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                Batch Size
              </label>
              <input
                type="number"
                value={batchSize}
                onChange={(e) => setBatchSize(Number(e.target.value))}
                min={1}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                Local Epochs
              </label>
              <input
                type="number"
                value={localEpochs}
                onChange={(e) => setLocalEpochs(Number(e.target.value))}
                min={1}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
          </div>
        </div>

        {/* Privacy settings */}
        <div>
          <h4 className="text-xs font-semibold text-[var(--dgr-text-secondary)] uppercase tracking-wider mb-3">
            Privacy Settings
          </h4>
          <div className="grid gap-4 sm:grid-cols-4">
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                Privacy Mechanism
              </label>
              <select
                value={privacy}
                onChange={(e) => setPrivacy(e.target.value as typeof privacy)}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              >
                <option value="dp">Differential Privacy</option>
                <option value="secure_aggregation">Secure Aggregation</option>
                <option value="both">Both</option>
                <option value="none">None</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                Epsilon Budget
              </label>
              <input
                type="number"
                value={epsilon}
                onChange={(e) => setEpsilon(Number(e.target.value))}
                step={0.1}
                min={0}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                Clip Norm
              </label>
              <input
                type="number"
                value={clipNorm}
                onChange={(e) => setClipNorm(Number(e.target.value))}
                step={0.1}
                min={0}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                Noise Sigma
              </label>
              <input
                type="number"
                value={noiseSigma}
                onChange={(e) => setNoiseSigma(Number(e.target.value))}
                step={0.001}
                min={0}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="submit"
            disabled={createJob.isPending}
            className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
          >
            {createJob.isPending && (
              <Loader2 className="h-4 w-4 animate-spin" />
            )}
            Create Job
          </button>
          {createJob.isError && (
            <span className="text-xs text-red-500">
              Failed to create job. Please try again.
            </span>
          )}
        </div>
      </form>
    </div>
  );
}

function JobDetail({ jobId }: { jobId: string }) {
  const { data: job, isLoading } = useFLJob(jobId);
  const startJob = useStartFLJob();
  const cancelJob = useCancelFLJob();

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading job..." />;
  }

  if (!job) {
    return (
      <EmptyState
        icon={Network}
        title="Job not found"
        description="The requested federated learning job could not be found."
      />
    );
  }

  const roundPct =
    job.totalRounds > 0
      ? Math.round((job.currentRound / job.totalRounds) * 100)
      : 0;

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
        <div className="flex items-start justify-between">
          <div>
            <h3 className="text-lg font-semibold text-[var(--dgr-text)]">
              {job.name}
            </h3>
            <p className="text-xs text-[var(--dgr-text-secondary)] mt-1">
              {job.description}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span
              className={cn(
                "rounded-full px-2.5 py-0.5 text-xs font-medium capitalize",
                JOB_STATUS_COLORS[job.status]
              )}
            >
              {job.status}
            </span>
            {job.status === "created" && (
              <button
                onClick={() => startJob.mutate(job.id)}
                disabled={startJob.isPending}
                className="flex items-center gap-1 rounded-lg bg-green-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-green-700 disabled:opacity-50"
              >
                {startJob.isPending ? (
                  <Loader2 className="h-3 w-3 animate-spin" />
                ) : (
                  <Play className="h-3 w-3" />
                )}
                Start
              </button>
            )}
            {(job.status === "training" || job.status === "recruiting") && (
              <button
                onClick={() => cancelJob.mutate(job.id)}
                disabled={cancelJob.isPending}
                className="flex items-center gap-1 rounded-lg bg-red-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-red-700 disabled:opacity-50"
              >
                {cancelJob.isPending ? (
                  <Loader2 className="h-3 w-3 animate-spin" />
                ) : (
                  <XCircle className="h-3 w-3" />
                )}
                Cancel
              </button>
            )}
          </div>
        </div>

        <div className="mt-4 grid gap-4 sm:grid-cols-4">
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Model
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              {job.modelArchitecture}
            </p>
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              {job.aggregationStrategy.toUpperCase()}
            </p>
          </div>
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Participants
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              {job.participantCount} / {job.maxParticipants}
            </p>
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              min: {job.minParticipants}
            </p>
          </div>
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Round Progress
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              {job.currentRound} / {job.totalRounds}
            </p>
            <div className="mt-1 h-1.5 w-full rounded-full bg-surface-200 dark:bg-surface-700">
              <div
                className="h-1.5 rounded-full bg-accent-500 transition-all"
                style={{ width: `${roundPct}%` }}
              />
            </div>
          </div>
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Privacy
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)] capitalize">
              {job.privacyMechanism.replace("_", " ")}
            </p>
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              epsilon: {job.epsilonUsed.toFixed(2)} / {job.epsilonBudget}
            </p>
          </div>
        </div>
      </div>

      <ParticipantsTable jobId={jobId} jobStatus={job.status} />
      <PrivacyBudgetMeter jobId={jobId} />
      <ConvergenceChart jobId={jobId} />
      <RoundHistoryTable jobId={jobId} />
      <GlobalModelSection jobId={jobId} jobStatus={job.status} />
    </div>
  );
}

function ParticipantsTable({
  jobId,
  jobStatus,
}: {
  jobId: string;
  jobStatus: FLJobStatus;
}) {
  const { data: participants, isLoading } = useFLParticipants(jobId);
  const enrollParticipant = useEnrollParticipant();
  const withdrawParticipant = useWithdrawParticipant();
  const [showEnroll, setShowEnroll] = useState(false);
  const [orgId, setOrgId] = useState("");
  const [orgName, setOrgName] = useState("");
  const [datasetSize, setDatasetSize] = useState(1000);

  const handleEnroll = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      enrollParticipant.mutate(
        { jobId, orgId, orgName, datasetSize },
        {
          onSuccess: () => {
            setShowEnroll(false);
            setOrgId("");
            setOrgName("");
            setDatasetSize(1000);
          },
        }
      );
    },
    [jobId, orgId, orgName, datasetSize, enrollParticipant]
  );

  const PARTICIPANT_STATUS_COLORS: Record<string, string> = {
    enrolled: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
    active: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
    training: "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400",
    submitted: "bg-indigo-100 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-400",
    withdrawn: "bg-surface-100 text-surface-500 dark:bg-surface-800 dark:text-surface-500",
    failed: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
  };

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-semibold text-[var(--dgr-text)]">
          <Users className="inline h-4 w-4 mr-1.5" />
          Participants
        </h3>
        {(jobStatus === "created" || jobStatus === "recruiting") && (
          <button
            onClick={() => setShowEnroll(!showEnroll)}
            className="flex items-center gap-1 rounded-lg bg-primary-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-600"
          >
            <Plus className="h-3 w-3" />
            Enroll
          </button>
        )}
      </div>

      {showEnroll && (
        <form
          onSubmit={handleEnroll}
          className="mb-4 grid gap-3 sm:grid-cols-4 rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 animate-fade-in"
        >
          <input
            type="text"
            value={orgId}
            onChange={(e) => setOrgId(e.target.value)}
            required
            placeholder="Organization ID"
            className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
          />
          <input
            type="text"
            value={orgName}
            onChange={(e) => setOrgName(e.target.value)}
            required
            placeholder="Organization Name"
            className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
          />
          <input
            type="number"
            value={datasetSize}
            onChange={(e) => setDatasetSize(Number(e.target.value))}
            min={1}
            placeholder="Dataset size"
            className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
          />
          <button
            type="submit"
            disabled={enrollParticipant.isPending}
            className="rounded-lg bg-accent-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-accent-700 disabled:opacity-50"
          >
            {enrollParticipant.isPending ? "Enrolling..." : "Enroll"}
          </button>
        </form>
      )}

      {isLoading ? (
        <div className="flex items-center justify-center py-6">
          <Loader2 className="h-5 w-5 animate-spin text-accent-500" />
        </div>
      ) : !participants || participants.length === 0 ? (
        <p className="py-4 text-center text-xs text-[var(--dgr-text-secondary)]">
          No participants enrolled yet.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-[var(--dgr-border)]">
                <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                  Organization
                </th>
                <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                  Status
                </th>
                <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                  Dataset Size
                </th>
                <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                  Rounds
                </th>
                <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                  Contribution
                </th>
                <th className="pb-2 text-right font-medium text-[var(--dgr-text-secondary)]">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody>
              {participants.map((p) => (
                <tr
                  key={p.id}
                  className="border-b border-[var(--dgr-border)] last:border-0"
                >
                  <td className="py-2 pr-3 font-medium text-[var(--dgr-text)]">
                    {p.orgName}
                  </td>
                  <td className="py-2 pr-3">
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-[10px] font-medium capitalize",
                        PARTICIPANT_STATUS_COLORS[p.status] || ""
                      )}
                    >
                      {p.status}
                    </span>
                  </td>
                  <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">
                    {p.datasetSize.toLocaleString()}
                  </td>
                  <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">
                    {p.roundsCompleted}
                  </td>
                  <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">
                    {(p.contribution * 100).toFixed(1)}%
                  </td>
                  <td className="py-2 text-right">
                    {p.status !== "withdrawn" && (
                      <button
                        onClick={() =>
                          withdrawParticipant.mutate({
                            jobId,
                            participantId: p.id,
                          })
                        }
                        className="text-[10px] text-red-500 hover:text-red-400"
                      >
                        Withdraw
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function PrivacyBudgetMeter({ jobId }: { jobId: string }) {
  const { data: budget } = usePrivacyBudget(jobId);

  if (!budget) return null;

  const epsilonPct =
    budget.epsilonBudget > 0
      ? Math.round((budget.epsilonUsed / budget.epsilonBudget) * 100)
      : 0;

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <Shield className="inline h-4 w-4 mr-1.5" />
        Privacy Budget
      </h3>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <div className="flex items-center justify-between text-xs mb-1">
            <span className="text-[var(--dgr-text)]">
              Epsilon ({budget.epsilonUsed.toFixed(2)} / {budget.epsilonBudget})
            </span>
            <span
              className={cn(
                "font-medium",
                epsilonPct > 80
                  ? "text-red-500"
                  : epsilonPct > 50
                    ? "text-yellow-500"
                    : "text-green-500"
              )}
            >
              {epsilonPct}% used
            </span>
          </div>
          <div className="h-4 w-full rounded-full bg-surface-200 dark:bg-surface-700">
            <div
              className={cn(
                "h-4 rounded-full transition-all",
                epsilonPct > 80
                  ? "bg-red-500"
                  : epsilonPct > 50
                    ? "bg-yellow-500"
                    : "bg-green-500"
              )}
              style={{ width: `${epsilonPct}%` }}
            />
          </div>
        </div>

        <div className="grid gap-2 grid-cols-2">
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-2 text-center">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Est. Rounds Remaining
            </p>
            <p className="text-sm font-bold text-[var(--dgr-text)]">
              {budget.estimatedRoundsRemaining}
            </p>
          </div>
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-2 text-center">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Privacy Guarantee
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              {budget.privacyGuarantee}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

function ConvergenceChart({ jobId }: { jobId: string }) {
  const { data: metrics } = useFLMetricsSummary(jobId);

  if (!metrics || metrics.lossHistory.length === 0) return null;

  const maxLoss = Math.max(...metrics.lossHistory.map((h) => h.loss));
  const minLoss = Math.min(...metrics.lossHistory.map((h) => h.loss));
  const lossRange = maxLoss - minLoss || 1;

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <TrendingDown className="inline h-4 w-4 mr-1.5" />
        Convergence (Loss over Rounds)
      </h3>

      <div className="grid gap-3 sm:grid-cols-3 mb-4">
        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center">
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">
            Latest Loss
          </p>
          <p className="text-sm font-bold text-[var(--dgr-text)]">
            {metrics.latestGlobalLoss.toFixed(4)}
          </p>
        </div>
        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center">
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">
            Latest Accuracy
          </p>
          <p className="text-sm font-bold text-[var(--dgr-text)]">
            {(metrics.latestGlobalAccuracy * 100).toFixed(1)}%
          </p>
        </div>
        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center">
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">
            Convergence Rate
          </p>
          <p className="text-sm font-bold text-[var(--dgr-text)]">
            {metrics.convergenceRate.toFixed(4)}
          </p>
        </div>
      </div>

      {/* Simple bar chart for loss history */}
      <div className="relative h-40 flex items-end gap-0.5">
        {metrics.lossHistory.map((point) => {
          const normalizedHeight =
            ((point.loss - minLoss) / lossRange) * 100;
          return (
            <div
              key={point.round}
              className="flex-1 min-w-[4px] group relative"
            >
              <div
                className="w-full bg-accent-500 rounded-t hover:bg-accent-400 transition-colors"
                style={{ height: `${Math.max(normalizedHeight, 2)}%` }}
              />
              <div className="hidden group-hover:block absolute bottom-full left-1/2 -translate-x-1/2 mb-1 rounded bg-surface-900 px-2 py-1 text-[9px] text-white whitespace-nowrap z-10">
                R{point.round}: {point.loss.toFixed(4)}
              </div>
            </div>
          );
        })}
      </div>
      <div className="flex justify-between mt-1 text-[9px] text-[var(--dgr-text-secondary)]">
        <span>Round 1</span>
        <span>Round {metrics.currentRound}</span>
      </div>
    </div>
  );
}

function RoundHistoryTable({ jobId }: { jobId: string }) {
  const { data: rounds } = useRoundHistory(jobId);

  if (!rounds || rounds.length === 0) return null;

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <Clock className="inline h-4 w-4 mr-1.5" />
        Round History
      </h3>

      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-[var(--dgr-border)]">
              <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                Round
              </th>
              <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                Participants
              </th>
              <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                Updates
              </th>
              <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                Loss
              </th>
              <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                Accuracy
              </th>
              <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                F1
              </th>
              <th className="pb-2 text-right font-medium text-[var(--dgr-text-secondary)]">
                Duration
              </th>
            </tr>
          </thead>
          <tbody>
            {rounds
              .slice()
              .reverse()
              .slice(0, 20)
              .map((r) => (
                <tr
                  key={r.round}
                  className="border-b border-[var(--dgr-border)] last:border-0"
                >
                  <td className="py-2 pr-3 font-medium text-[var(--dgr-text)]">
                    {r.round}
                  </td>
                  <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">
                    {r.participantsActive}
                  </td>
                  <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">
                    {r.updatesReceived}
                  </td>
                  <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">
                    {r.globalLoss.toFixed(4)}
                  </td>
                  <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">
                    {(r.globalAccuracy * 100).toFixed(1)}%
                  </td>
                  <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">
                    {r.globalF1.toFixed(3)}
                  </td>
                  <td className="py-2 text-right text-[var(--dgr-text-secondary)]">
                    {r.aggregationTime.toFixed(1)}s
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function GlobalModelSection({
  jobId,
  jobStatus,
}: {
  jobId: string;
  jobStatus: FLJobStatus;
}) {
  const { data: model } = useGlobalModel(jobId);

  if (!model || jobStatus === "created") return null;

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <Zap className="inline h-4 w-4 mr-1.5" />
        Global Model
      </h3>

      <div className="grid gap-3 sm:grid-cols-3 mb-4">
        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">Round</p>
          <p className="text-xs font-medium text-[var(--dgr-text)]">
            {model.round}
          </p>
        </div>
        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">Size</p>
          <p className="text-xs font-medium text-[var(--dgr-text)]">
            {(model.size / 1024 / 1024).toFixed(1)} MB
          </p>
        </div>
        <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
          <p className="text-[10px] text-[var(--dgr-text-secondary)]">
            Checksum
          </p>
          <p className="text-xs font-mono text-[var(--dgr-text)] truncate">
            {model.checksum}
          </p>
        </div>
      </div>

      <a
        href={model.url}
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex items-center gap-1.5 rounded-lg bg-accent-600 px-4 py-2 text-xs font-medium text-white hover:bg-accent-700"
      >
        <Download className="h-3.5 w-3.5" />
        Download Global Model
      </a>
    </div>
  );
}
