"use client";

import { useState, useCallback } from "react";
import {
  Cpu,
  Loader2,
  AlertCircle,
  CheckCircle2,
  Play,
  XCircle,
  Plus,
  ArrowLeft,
  ArrowRight,
  Download,
  Trash2,
  Rocket,
  TrendingDown,
  BarChart3,
  Dna,
  Brain,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  useBaseModels,
  useFinetuneJobs,
  useFinetuneJob,
  useCreateFinetuneJob,
  useStartFinetuneJob,
  useCancelFinetuneJob,
  useDeleteFinetuneJob,
  useTrainingMetrics,
  useEvaluationResults,
  useDeployModel,
  useEstimateCost,
  useValidateDataset,
  type FinetuneJobStatus,
  type FinetuneJobFilters,
  type BaseModel,
  type DeploymentStatus,
} from "@/lib/api/finetuning";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";

const JOB_STATUS_COLORS: Record<FinetuneJobStatus, string> = {
  created: "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400",
  validating: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
  queued: "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
  training: "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400",
  evaluating: "bg-indigo-100 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-400",
  completed: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
  failed: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
  cancelled: "bg-surface-100 text-surface-500 dark:bg-surface-800 dark:text-surface-500",
};

const DEPLOY_STATUS_COLORS: Record<DeploymentStatus, string> = {
  not_deployed: "bg-surface-100 text-surface-500 dark:bg-surface-800 dark:text-surface-500",
  deploying: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
  active: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
  scaling: "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
  failed: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
  terminated: "bg-surface-100 text-surface-500 dark:bg-surface-800 dark:text-surface-500",
};

const MODALITY_ICONS: Record<string, string> = {
  protein: "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400",
  dna: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
  rna: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
  single_cell: "bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400",
  multimodal: "bg-pink-100 text-pink-700 dark:bg-pink-900/30 dark:text-pink-400",
};

type ViewMode = "catalog" | "wizard" | "jobs" | "detail";

export default function FinetuningPage() {
  const [view, setView] = useState<ViewMode>("jobs");
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [selectedBaseModel, setSelectedBaseModel] = useState<BaseModel | null>(null);

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          {(view === "detail" || view === "wizard" || view === "catalog") && (
            <button
              onClick={() => {
                setView("jobs");
                setSelectedJobId(null);
                setSelectedBaseModel(null);
              }}
              className="flex items-center gap-1 text-xs text-accent-500 hover:text-accent-400 mb-2"
            >
              <ArrowLeft className="h-3 w-3" />
              Back
            </button>
          )}
          <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
            Model Fine-tuning Studio
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            Fine-tune foundation models on your proprietary datasets.
          </p>
        </div>
        {view === "jobs" && (
          <button
            onClick={() => setView("catalog")}
            className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-4 py-2 text-sm font-medium text-white hover:bg-accent-700"
          >
            <Plus className="h-4 w-4" />
            New Job
          </button>
        )}
      </div>

      {/* Tab bar */}
      {view === "jobs" && (
        <div className="flex gap-1 rounded-lg bg-[var(--dgr-bg-secondary)] border border-[var(--dgr-border)] p-1 w-fit">
          <button
            onClick={() => setView("jobs")}
            className={cn(
              "rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
              "bg-accent-600 text-white"
            )}
          >
            Jobs Dashboard
          </button>
          <button
            onClick={() => setView("catalog")}
            className="rounded-md px-3 py-1.5 text-xs font-medium text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
          >
            Model Catalog
          </button>
        </div>
      )}

      {view === "catalog" && (
        <ModelCatalog
          onSelect={(model) => {
            setSelectedBaseModel(model);
            setView("wizard");
          }}
        />
      )}
      {view === "wizard" && selectedBaseModel && (
        <CreateJobWizard
          baseModel={selectedBaseModel}
          onComplete={() => {
            setView("jobs");
            setSelectedBaseModel(null);
          }}
        />
      )}
      {view === "jobs" && (
        <JobsDashboard
          onSelect={(id) => {
            setSelectedJobId(id);
            setView("detail");
          }}
        />
      )}
      {view === "detail" && selectedJobId && (
        <JobDetail jobId={selectedJobId} />
      )}
    </div>
  );
}

function ModelCatalog({ onSelect }: { onSelect: (model: BaseModel) => void }) {
  const { data: models, isLoading } = useBaseModels();

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading models..." />;
  }

  if (!models || models.length === 0) {
    return (
      <EmptyState
        icon={Brain}
        title="No base models available"
        description="Base models are not yet configured. Contact your administrator."
      />
    );
  }

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {models.map((model) => (
        <button
          key={model.id}
          onClick={() => onSelect(model)}
          className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5 text-left hover:border-accent-500/50 transition-colors"
        >
          <div className="flex items-start justify-between mb-3">
            <div className="flex items-center gap-2">
              <div
                className={cn(
                  "flex h-8 w-8 items-center justify-center rounded-lg",
                  MODALITY_ICONS[model.modality] || MODALITY_ICONS.multimodal
                )}
              >
                {model.modality === "protein" ? (
                  <Brain className="h-4 w-4" />
                ) : (
                  <Dna className="h-4 w-4" />
                )}
              </div>
              <div>
                <h4 className="text-sm font-semibold text-[var(--dgr-text)]">
                  {model.name}
                </h4>
                <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                  {model.architecture} | {model.parameterCount}
                </p>
              </div>
            </div>
          </div>
          <p className="text-xs text-[var(--dgr-text-secondary)] mb-3 line-clamp-2">
            {model.description}
          </p>
          <div className="flex flex-wrap gap-1 mb-2">
            {model.supportedTasks.slice(0, 4).map((task) => (
              <span
                key={task}
                className="rounded bg-surface-100 px-1.5 py-0.5 text-[9px] text-[var(--dgr-text-secondary)] dark:bg-surface-800"
              >
                {task}
              </span>
            ))}
          </div>
          <div className="flex items-center justify-between text-[10px] text-[var(--dgr-text-secondary)]">
            <span>GPU: {model.gpuMemoryRequired}</span>
            <span>Max seq: {model.maxSequenceLength.toLocaleString()}</span>
          </div>
        </button>
      ))}
    </div>
  );
}

function CreateJobWizard({
  baseModel,
  onComplete,
}: {
  baseModel: BaseModel;
  onComplete: () => void;
}) {
  const [step, setStep] = useState(0);
  const createJob = useCreateFinetuneJob();
  const estimateCost = useEstimateCost();
  const validateDataset = useValidateDataset();

  // Form state
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [projectId, setProjectId] = useState("");
  const [task, setTask] = useState(baseModel.supportedTasks[0] || "classification");
  const [datasetUrl, setDatasetUrl] = useState("");
  const [lr, setLr] = useState(0.00002);
  const [batchSize, setBatchSize] = useState(16);
  const [epochs, setEpochs] = useState(3);
  const [warmupSteps, setWarmupSteps] = useState(100);
  const [weightDecay, setWeightDecay] = useState(0.01);
  const [loraRank, setLoraRank] = useState<number | null>(16);
  const [loraAlpha, setLoraAlpha] = useState<number | null>(32);
  const [gradAccum, setGradAccum] = useState(1);
  const [fp16, setFp16] = useState(true);
  const [maxSeqLen, setMaxSeqLen] = useState(baseModel.maxSequenceLength);
  const [gpuType, setGpuType] = useState("a100_80gb");
  const [gpuCount, setGpuCount] = useState(1);

  const steps = [
    "Model & Dataset",
    "Hyperparameters",
    "Cost Estimate",
    "Launch",
  ];

  const handleValidateDataset = useCallback(() => {
    if (datasetUrl) {
      validateDataset.mutate({ datasetUrl, baseModelId: baseModel.id, task });
    }
  }, [datasetUrl, baseModel.id, task, validateDataset]);

  const handleEstimateCost = useCallback(() => {
    estimateCost.mutate({
      baseModelId: baseModel.id,
      datasetSize: validateDataset.data?.totalSamples || 10000,
      epochs,
      batchSize,
      gpuType,
      gpuCount,
      loraEnabled: loraRank !== null,
    });
  }, [baseModel.id, validateDataset.data, epochs, batchSize, gpuType, gpuCount, loraRank, estimateCost]);

  const handleSubmit = useCallback(() => {
    createJob.mutate(
      {
        name,
        description,
        projectId,
        baseModelId: baseModel.id,
        task,
        datasetUrl,
        hyperparameters: {
          learningRate: lr,
          batchSize,
          epochs,
          warmupSteps,
          weightDecay,
          loraRank,
          loraAlpha,
          gradientAccumulationSteps: gradAccum,
          fp16,
          maxSequenceLength: maxSeqLen,
        },
        gpuType,
        gpuCount,
      },
      { onSuccess: onComplete }
    );
  }, [
    name, description, projectId, baseModel.id, task, datasetUrl,
    lr, batchSize, epochs, warmupSteps, weightDecay, loraRank, loraAlpha,
    gradAccum, fp16, maxSeqLen, gpuType, gpuCount, createJob, onComplete,
  ]);

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      {/* Progress steps */}
      <div className="flex items-center gap-2 mb-6">
        {steps.map((s, i) => (
          <div key={s} className="flex items-center gap-2">
            <div
              className={cn(
                "flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-medium",
                i <= step
                  ? "bg-accent-600 text-white"
                  : "bg-surface-200 text-surface-500 dark:bg-surface-700"
              )}
            >
              {i + 1}
            </div>
            <span
              className={cn(
                "text-xs font-medium",
                i <= step
                  ? "text-[var(--dgr-text)]"
                  : "text-[var(--dgr-text-secondary)]"
              )}
            >
              {s}
            </span>
            {i < steps.length - 1 && (
              <div className="h-px w-8 bg-[var(--dgr-border)]" />
            )}
          </div>
        ))}
      </div>

      {/* Step 0: Model & Dataset */}
      {step === 0 && (
        <div className="space-y-4 animate-fade-in">
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 flex items-center gap-3">
            <Cpu className="h-5 w-5 text-accent-500" />
            <div>
              <p className="text-xs font-medium text-[var(--dgr-text)]">
                {baseModel.name}
              </p>
              <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                {baseModel.parameterCount} | {baseModel.modality}
              </p>
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Job Name
              </label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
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
                Task
              </label>
              <select
                value={task}
                onChange={(e) => setTask(e.target.value)}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              >
                {baseModel.supportedTasks.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Dataset URL
              </label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={datasetUrl}
                  onChange={(e) => setDatasetUrl(e.target.value)}
                  required
                  placeholder="s3://bucket/dataset.parquet"
                  className="flex-1 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                />
                <button
                  type="button"
                  onClick={handleValidateDataset}
                  disabled={!datasetUrl || validateDataset.isPending}
                  className="rounded-lg bg-primary-700 px-3 py-2 text-xs font-medium text-white hover:bg-primary-600 disabled:opacity-50"
                >
                  {validateDataset.isPending ? "Validating..." : "Validate"}
                </button>
              </div>
            </div>
          </div>

          {validateDataset.data && (
            <div
              className={cn(
                "rounded-lg p-3 text-xs",
                validateDataset.data.valid
                  ? "bg-green-50 text-green-700 dark:bg-green-900/20 dark:text-green-400"
                  : "bg-red-50 text-red-700 dark:bg-red-900/20 dark:text-red-400"
              )}
            >
              <div className="flex items-center gap-2 mb-1">
                {validateDataset.data.valid ? (
                  <CheckCircle2 className="h-4 w-4" />
                ) : (
                  <XCircle className="h-4 w-4" />
                )}
                <span className="font-medium">
                  {validateDataset.data.valid
                    ? "Dataset valid"
                    : "Dataset has issues"}
                </span>
              </div>
              <p>
                {validateDataset.data.totalSamples.toLocaleString()} samples
                (train: {validateDataset.data.trainSamples.toLocaleString()},
                val: {validateDataset.data.valSamples.toLocaleString()}, test:{" "}
                {validateDataset.data.testSamples.toLocaleString()})
              </p>
              {validateDataset.data.warnings.map((w, i) => (
                <p key={i} className="mt-0.5 text-yellow-600">
                  Warning: {w}
                </p>
              ))}
              {validateDataset.data.errors.map((e, i) => (
                <p key={i} className="mt-0.5 text-red-600">
                  Error: {e}
                </p>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Step 1: Hyperparameters */}
      {step === 1 && (
        <div className="space-y-4 animate-fade-in">
          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Learning Rate
              </label>
              <input
                type="number"
                value={lr}
                onChange={(e) => setLr(Number(e.target.value))}
                step={0.000001}
                min={0}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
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
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Epochs
              </label>
              <input
                type="number"
                value={epochs}
                onChange={(e) => setEpochs(Number(e.target.value))}
                min={1}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Warmup Steps
              </label>
              <input
                type="number"
                value={warmupSteps}
                onChange={(e) => setWarmupSteps(Number(e.target.value))}
                min={0}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Weight Decay
              </label>
              <input
                type="number"
                value={weightDecay}
                onChange={(e) => setWeightDecay(Number(e.target.value))}
                step={0.001}
                min={0}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Gradient Accumulation Steps
              </label>
              <input
                type="number"
                value={gradAccum}
                onChange={(e) => setGradAccum(Number(e.target.value))}
                min={1}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                LoRA Rank (null to disable)
              </label>
              <input
                type="number"
                value={loraRank ?? ""}
                onChange={(e) =>
                  setLoraRank(e.target.value ? Number(e.target.value) : null)
                }
                min={1}
                placeholder="16"
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                LoRA Alpha
              </label>
              <input
                type="number"
                value={loraAlpha ?? ""}
                onChange={(e) =>
                  setLoraAlpha(e.target.value ? Number(e.target.value) : null)
                }
                min={1}
                placeholder="32"
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Max Sequence Length
              </label>
              <input
                type="number"
                value={maxSeqLen}
                onChange={(e) => setMaxSeqLen(Number(e.target.value))}
                min={1}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
          </div>
          <div className="flex items-center gap-3">
            <label className="flex items-center gap-2 text-xs text-[var(--dgr-text)]">
              <input
                type="checkbox"
                checked={fp16}
                onChange={(e) => setFp16(e.target.checked)}
                className="rounded"
              />
              FP16 Mixed Precision
            </label>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                GPU Type
              </label>
              <select
                value={gpuType}
                onChange={(e) => setGpuType(e.target.value)}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              >
                <option value="a100_40gb">A100 40GB</option>
                <option value="a100_80gb">A100 80GB</option>
                <option value="h100_80gb">H100 80GB</option>
                <option value="l40s_48gb">L40S 48GB</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                GPU Count
              </label>
              <input
                type="number"
                value={gpuCount}
                onChange={(e) => setGpuCount(Number(e.target.value))}
                min={1}
                max={8}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
          </div>
        </div>
      )}

      {/* Step 2: Cost Estimate */}
      {step === 2 && (
        <div className="space-y-4 animate-fade-in">
          {!estimateCost.data && !estimateCost.isPending && (
            <div className="text-center py-6">
              <p className="text-sm text-[var(--dgr-text-secondary)] mb-3">
                Click below to estimate the cost of this fine-tuning job.
              </p>
              <button
                onClick={handleEstimateCost}
                className="rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white hover:bg-primary-600"
              >
                Estimate Cost
              </button>
            </div>
          )}
          {estimateCost.isPending && (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="h-5 w-5 animate-spin text-accent-500" />
            </div>
          )}
          {estimateCost.data && (
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-4 text-center">
                <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                  Estimated Cost
                </p>
                <p className="text-2xl font-bold text-[var(--dgr-text)]">
                  ${estimateCost.data.estimatedCostUsd.toFixed(2)}
                </p>
              </div>
              <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-4 text-center">
                <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                  GPU Hours
                </p>
                <p className="text-2xl font-bold text-[var(--dgr-text)]">
                  {estimateCost.data.estimatedGpuHours.toFixed(1)}
                </p>
                <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                  {estimateCost.data.gpuType} x{estimateCost.data.gpuCount}
                </p>
              </div>
              <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-4 text-center">
                <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                  Est. Training Time
                </p>
                <p className="text-lg font-bold text-[var(--dgr-text)]">
                  {estimateCost.data.estimatedTrainingTime}
                </p>
              </div>
              <div className="sm:col-span-3 rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-4">
                <p className="text-xs font-medium text-[var(--dgr-text)] mb-2">
                  Cost Breakdown
                </p>
                <div className="grid grid-cols-3 gap-4 text-xs">
                  <div>
                    <p className="text-[var(--dgr-text-secondary)]">Compute</p>
                    <p className="font-medium text-[var(--dgr-text)]">
                      ${estimateCost.data.breakdown.compute.toFixed(2)}
                    </p>
                  </div>
                  <div>
                    <p className="text-[var(--dgr-text-secondary)]">Storage</p>
                    <p className="font-medium text-[var(--dgr-text)]">
                      ${estimateCost.data.breakdown.storage.toFixed(2)}
                    </p>
                  </div>
                  <div>
                    <p className="text-[var(--dgr-text-secondary)]">
                      Networking
                    </p>
                    <p className="font-medium text-[var(--dgr-text)]">
                      ${estimateCost.data.breakdown.networking.toFixed(2)}
                    </p>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Step 3: Launch */}
      {step === 3 && (
        <div className="space-y-4 animate-fade-in">
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-4">
            <h4 className="text-xs font-semibold text-[var(--dgr-text)] mb-3">
              Job Summary
            </h4>
            <div className="grid gap-2 sm:grid-cols-2 text-xs">
              <div>
                <span className="text-[var(--dgr-text-secondary)]">Name:</span>{" "}
                <span className="text-[var(--dgr-text)] font-medium">{name}</span>
              </div>
              <div>
                <span className="text-[var(--dgr-text-secondary)]">
                  Base Model:
                </span>{" "}
                <span className="text-[var(--dgr-text)] font-medium">
                  {baseModel.name}
                </span>
              </div>
              <div>
                <span className="text-[var(--dgr-text-secondary)]">Task:</span>{" "}
                <span className="text-[var(--dgr-text)] font-medium">{task}</span>
              </div>
              <div>
                <span className="text-[var(--dgr-text-secondary)]">
                  Epochs:
                </span>{" "}
                <span className="text-[var(--dgr-text)] font-medium">
                  {epochs}
                </span>
              </div>
              <div>
                <span className="text-[var(--dgr-text-secondary)]">
                  GPU:
                </span>{" "}
                <span className="text-[var(--dgr-text)] font-medium">
                  {gpuType} x{gpuCount}
                </span>
              </div>
              <div>
                <span className="text-[var(--dgr-text-secondary)]">
                  LoRA:
                </span>{" "}
                <span className="text-[var(--dgr-text)] font-medium">
                  {loraRank ? `rank=${loraRank}, alpha=${loraAlpha}` : "Disabled"}
                </span>
              </div>
            </div>
          </div>

          <button
            onClick={handleSubmit}
            disabled={createJob.isPending}
            className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
          >
            {createJob.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Rocket className="h-4 w-4" />
            )}
            Launch Fine-tuning Job
          </button>

          {createJob.isError && (
            <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
              <AlertCircle className="h-4 w-4 shrink-0" />
              Failed to create job. Please try again.
            </div>
          )}
        </div>
      )}

      {/* Navigation */}
      <div className="flex items-center justify-between mt-6 pt-4 border-t border-[var(--dgr-border)]">
        <button
          onClick={() => setStep((s) => Math.max(0, s - 1))}
          disabled={step === 0}
          className="flex items-center gap-1 text-xs text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)] disabled:opacity-50"
        >
          <ArrowLeft className="h-3 w-3" />
          Previous
        </button>
        {step < steps.length - 1 && (
          <button
            onClick={() => {
              if (step === 1) handleEstimateCost();
              setStep((s) => Math.min(steps.length - 1, s + 1));
            }}
            className="flex items-center gap-1 text-xs text-accent-500 hover:text-accent-400"
          >
            Next
            <ArrowRight className="h-3 w-3" />
          </button>
        )}
      </div>
    </div>
  );
}

function JobsDashboard({
  onSelect,
}: {
  onSelect: (id: string) => void;
}) {
  const [filters, setFilters] = useState<FinetuneJobFilters>({});
  const { data: jobs, isLoading } = useFinetuneJobs(filters);
  const startJob = useStartFinetuneJob();
  const cancelJob = useCancelFinetuneJob();
  const deleteJob = useDeleteFinetuneJob();

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading jobs..." />;
  }

  if (!jobs || jobs.length === 0) {
    return (
      <EmptyState
        icon={Cpu}
        title="No fine-tuning jobs"
        description="Select a base model to start fine-tuning."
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
              status: (e.target.value as FinetuneJobStatus) || undefined,
            }))
          }
          className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
        >
          <option value="">All Statuses</option>
          <option value="created">Created</option>
          <option value="training">Training</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      <div className="space-y-3">
        {jobs.map((job) => {
          const stepPct =
            job.totalSteps > 0
              ? Math.round((job.currentStep / job.totalSteps) * 100)
              : 0;
          return (
            <div
              key={job.id}
              className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4"
            >
              <div className="flex items-start justify-between">
                <button
                  onClick={() => onSelect(job.id)}
                  className="text-left"
                >
                  <h4 className="text-sm font-semibold text-[var(--dgr-text)] hover:text-accent-500">
                    {job.name}
                  </h4>
                  <p className="text-[10px] text-[var(--dgr-text-secondary)] mt-0.5">
                    {job.baseModelName} | {job.task} | {job.gpuType} x{job.gpuCount}
                  </p>
                </button>
                <div className="flex items-center gap-2">
                  <span
                    className={cn(
                      "rounded-full px-2.5 py-0.5 text-[10px] font-medium capitalize",
                      JOB_STATUS_COLORS[job.status]
                    )}
                  >
                    {job.status}
                  </span>
                  {job.deploymentStatus !== "not_deployed" && (
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-[10px] font-medium capitalize",
                        DEPLOY_STATUS_COLORS[job.deploymentStatus]
                      )}
                    >
                      {job.deploymentStatus.replace("_", " ")}
                    </span>
                  )}
                </div>
              </div>

              {(job.status === "training" || job.status === "evaluating") && (
                <div className="mt-3">
                  <div className="flex items-center justify-between text-[10px] text-[var(--dgr-text-secondary)] mb-1">
                    <span>
                      Epoch {job.currentEpoch}/{job.totalEpochs} | Step{" "}
                      {job.currentStep}/{job.totalSteps}
                    </span>
                    <span>{stepPct}%</span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-surface-200 dark:bg-surface-700">
                    <div
                      className="h-2 rounded-full bg-accent-500 transition-all"
                      style={{ width: `${stepPct}%` }}
                    />
                  </div>
                  <div className="flex gap-4 mt-2 text-[10px]">
                    {job.trainLoss !== null && (
                      <span className="text-[var(--dgr-text-secondary)]">
                        Train Loss: {job.trainLoss.toFixed(4)}
                      </span>
                    )}
                    {job.valLoss !== null && (
                      <span className="text-[var(--dgr-text-secondary)]">
                        Val Loss: {job.valLoss.toFixed(4)}
                      </span>
                    )}
                    {job.estimatedTimeRemaining && (
                      <span className="text-[var(--dgr-text-secondary)]">
                        ETA: {job.estimatedTimeRemaining}
                      </span>
                    )}
                  </div>
                </div>
              )}

              <div className="flex items-center gap-2 mt-3">
                {job.status === "created" && (
                  <button
                    onClick={() => startJob.mutate(job.id)}
                    disabled={startJob.isPending}
                    className="flex items-center gap-1 rounded-lg bg-green-600 px-3 py-1 text-[10px] font-medium text-white hover:bg-green-700 disabled:opacity-50"
                  >
                    <Play className="h-3 w-3" />
                    Start
                  </button>
                )}
                {(job.status === "training" || job.status === "queued") && (
                  <button
                    onClick={() => cancelJob.mutate(job.id)}
                    disabled={cancelJob.isPending}
                    className="flex items-center gap-1 rounded-lg bg-red-600 px-3 py-1 text-[10px] font-medium text-white hover:bg-red-700 disabled:opacity-50"
                  >
                    <XCircle className="h-3 w-3" />
                    Cancel
                  </button>
                )}
                {(job.status === "completed" || job.status === "failed" || job.status === "cancelled") && (
                  <button
                    onClick={() => deleteJob.mutate(job.id)}
                    disabled={deleteJob.isPending}
                    className="flex items-center gap-1 rounded-lg border border-red-300 px-3 py-1 text-[10px] font-medium text-red-600 hover:bg-red-50 disabled:opacity-50 dark:border-red-800 dark:text-red-400 dark:hover:bg-red-900/20"
                  >
                    <Trash2 className="h-3 w-3" />
                    Delete
                  </button>
                )}
                <span className="text-[10px] text-[var(--dgr-text-secondary)]">
                  Cost: ${job.costUsd.toFixed(2)}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function JobDetail({ jobId }: { jobId: string }) {
  const { data: job, isLoading } = useFinetuneJob(jobId);
  const { data: metrics } = useTrainingMetrics(jobId);
  const { data: evalResults } = useEvaluationResults(jobId);
  const deployModel = useDeployModel();
  const [showDeploy, setShowDeploy] = useState(false);
  const [instanceType, setInstanceType] = useState("ml.g5.xlarge");
  const [minReplicas, setMinReplicas] = useState(1);
  const [maxReplicas, setMaxReplicas] = useState(3);

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading job details..." />;
  }

  if (!job) {
    return (
      <EmptyState
        icon={Cpu}
        title="Job not found"
        description="The requested fine-tuning job could not be found."
      />
    );
  }

  return (
    <div className="space-y-4">
      {/* Job header */}
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
        <div className="flex items-start justify-between mb-4">
          <div>
            <h3 className="text-lg font-semibold text-[var(--dgr-text)]">
              {job.name}
            </h3>
            <p className="text-xs text-[var(--dgr-text-secondary)] mt-1">
              {job.description}
            </p>
          </div>
          <span
            className={cn(
              "rounded-full px-2.5 py-0.5 text-xs font-medium capitalize",
              JOB_STATUS_COLORS[job.status]
            )}
          >
            {job.status}
          </span>
        </div>

        <div className="grid gap-3 sm:grid-cols-4">
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Base Model
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              {job.baseModelName}
            </p>
          </div>
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Task
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              {job.task}
            </p>
          </div>
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Best Val Loss
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              {job.bestValLoss?.toFixed(4) ?? "N/A"}
            </p>
          </div>
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Cost
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              ${job.costUsd.toFixed(2)}
            </p>
          </div>
        </div>
      </div>

      {/* Training Metrics Charts */}
      {metrics && metrics.trainLossHistory.length > 0 && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            <TrendingDown className="inline h-4 w-4 mr-1.5" />
            Training Metrics
          </h3>

          <div className="grid gap-3 sm:grid-cols-3 mb-4">
            <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center">
              <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                GPU Utilization
              </p>
              <p className="text-sm font-bold text-[var(--dgr-text)]">
                {metrics.gpuUtilization}%
              </p>
            </div>
            <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center">
              <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                GPU Memory
              </p>
              <p className="text-sm font-bold text-[var(--dgr-text)]">
                {metrics.gpuMemoryUsed}
              </p>
            </div>
            <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center">
              <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                Throughput
              </p>
              <p className="text-sm font-bold text-[var(--dgr-text)]">
                {metrics.throughputSamplesPerSec.toFixed(1)} samples/s
              </p>
            </div>
          </div>

          {/* Loss curves as bar chart */}
          <div className="space-y-4">
            <div>
              <p className="text-xs font-medium text-[var(--dgr-text)] mb-2">
                Loss Curves
              </p>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[var(--dgr-border)]">
                      <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                        Epoch
                      </th>
                      <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                        Step
                      </th>
                      <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                        Train Loss
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {metrics.trainLossHistory
                      .filter((_, i) =>
                        metrics.trainLossHistory.length > 20
                          ? i % Math.ceil(metrics.trainLossHistory.length / 20) === 0
                          : true
                      )
                      .map((point) => (
                        <tr
                          key={point.step}
                          className="border-b border-[var(--dgr-border)] last:border-0"
                        >
                          <td className="py-1 pr-3 text-[var(--dgr-text)]">
                            {point.epoch}
                          </td>
                          <td className="py-1 pr-3 text-right text-[var(--dgr-text)]">
                            {point.step}
                          </td>
                          <td className="py-1 pr-3 text-right text-[var(--dgr-text)]">
                            {point.loss.toFixed(4)}
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Evaluation Results */}
      {evalResults && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            <BarChart3 className="inline h-4 w-4 mr-1.5" />
            Evaluation Results
          </h3>

          <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6 mb-4">
            {[
              { label: "Test Loss", value: evalResults.testLoss.toFixed(4) },
              { label: "Accuracy", value: `${(evalResults.testAccuracy * 100).toFixed(1)}%` },
              { label: "F1 Score", value: evalResults.testF1.toFixed(3) },
              { label: "Precision", value: evalResults.testPrecision.toFixed(3) },
              { label: "Recall", value: evalResults.testRecall.toFixed(3) },
              { label: "AUROC", value: evalResults.testAuroc.toFixed(3) },
            ].map((m) => (
              <div
                key={m.label}
                className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center"
              >
                <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                  {m.label}
                </p>
                <p className="text-sm font-bold text-[var(--dgr-text)]">
                  {m.value}
                </p>
              </div>
            ))}
          </div>

          {/* Confusion Matrix */}
          {evalResults.confusionMatrix.labels.length > 0 && (
            <div className="mb-4">
              <p className="text-xs font-medium text-[var(--dgr-text)] mb-2">
                Confusion Matrix
              </p>
              <div className="overflow-x-auto">
                <table className="text-[10px]">
                  <thead>
                    <tr>
                      <th className="p-1 text-left text-[var(--dgr-text-secondary)]">
                        Actual \ Predicted
                      </th>
                      {evalResults.confusionMatrix.labels.map((label) => (
                        <th
                          key={label}
                          className="p-1 text-center font-medium text-[var(--dgr-text)]"
                        >
                          {label}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {evalResults.confusionMatrix.matrix.map((row, i) => (
                      <tr key={i}>
                        <td className="p-1 font-medium text-[var(--dgr-text)]">
                          {evalResults.confusionMatrix.labels[i]}
                        </td>
                        {row.map((val, j) => {
                          const isDiagonal = i === j;
                          return (
                            <td
                              key={j}
                              className={cn(
                                "p-1 text-center",
                                isDiagonal
                                  ? "bg-green-100 font-bold text-green-700 dark:bg-green-900/30 dark:text-green-400"
                                  : "text-[var(--dgr-text-secondary)]"
                              )}
                            >
                              {val}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* ROC data table */}
          {evalResults.rocCurveData.length > 0 && (
            <div>
              <p className="text-xs font-medium text-[var(--dgr-text)] mb-2">
                ROC AUC by Class
              </p>
              <div className="flex flex-wrap gap-3">
                {evalResults.rocCurveData.map((curve) => (
                  <div
                    key={curve.label}
                    className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] px-3 py-2"
                  >
                    <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                      {curve.label}
                    </p>
                    <p className="text-xs font-bold text-[var(--dgr-text)]">
                      AUC: {curve.auc.toFixed(3)}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Deployment Panel */}
      {job.status === "completed" && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            <Rocket className="inline h-4 w-4 mr-1.5" />
            Model Deployment
          </h3>

          {job.deploymentStatus === "active" && job.deploymentEndpoint && (
            <div className="rounded-lg bg-green-50 border border-green-200 p-3 mb-4 dark:bg-green-900/20 dark:border-green-800">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-green-500" />
                <span className="text-xs font-medium text-green-700 dark:text-green-400">
                  Model deployed and active
                </span>
              </div>
              <p className="mt-1 text-xs font-mono text-green-600 dark:text-green-400">
                {job.deploymentEndpoint}
              </p>
            </div>
          )}

          {job.deploymentStatus === "not_deployed" && !showDeploy && (
            <button
              onClick={() => setShowDeploy(true)}
              className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-4 py-2 text-xs font-medium text-white hover:bg-accent-700"
            >
              <Rocket className="h-3.5 w-3.5" />
              Deploy Model
            </button>
          )}

          {showDeploy && job.deploymentStatus === "not_deployed" && (
            <div className="grid gap-3 sm:grid-cols-3 animate-fade-in">
              <div>
                <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                  Instance Type
                </label>
                <select
                  value={instanceType}
                  onChange={(e) => setInstanceType(e.target.value)}
                  className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                >
                  <option value="ml.g5.xlarge">ml.g5.xlarge (A10G)</option>
                  <option value="ml.g5.2xlarge">ml.g5.2xlarge (A10G)</option>
                  <option value="ml.p4d.24xlarge">ml.p4d.24xlarge (A100)</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                  Min Replicas
                </label>
                <input
                  type="number"
                  value={minReplicas}
                  onChange={(e) => setMinReplicas(Number(e.target.value))}
                  min={1}
                  className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                />
              </div>
              <div>
                <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">
                  Max Replicas
                </label>
                <input
                  type="number"
                  value={maxReplicas}
                  onChange={(e) => setMaxReplicas(Number(e.target.value))}
                  min={1}
                  className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                />
              </div>
              <div className="sm:col-span-3">
                <button
                  onClick={() =>
                    deployModel.mutate({
                      jobId,
                      instanceType,
                      minReplicas,
                      maxReplicas,
                      targetConcurrency: 10,
                      autoscaleMetric: "gpu",
                    })
                  }
                  disabled={deployModel.isPending}
                  className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-4 py-2 text-xs font-medium text-white hover:bg-accent-700 disabled:opacity-50"
                >
                  {deployModel.isPending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Rocket className="h-3.5 w-3.5" />
                  )}
                  Deploy
                </button>
              </div>
            </div>
          )}

          {/* Download model */}
          {job.modelUrl && (
            <div className="mt-4">
              <a
                href={job.modelUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--dgr-border)] px-4 py-2 text-xs font-medium text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
              >
                <Download className="h-3.5 w-3.5" />
                Download Model Weights
              </a>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
