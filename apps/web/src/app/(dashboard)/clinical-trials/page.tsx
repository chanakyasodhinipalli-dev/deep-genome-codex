"use client";

import { useState, useCallback } from "react";
import {
  Stethoscope,
  Loader2,
  AlertCircle,
  CheckCircle2,
  XCircle,
  Plus,
  ArrowLeft,
  Users,
  FileUp,
  AlertTriangle,
  BarChart3,
  Link2,
  Dna,
  ClipboardCheck,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  useTrials,
  useTrial,
  useCreateTrial,
  useUpdateTrial,
  useCohorts,
  useCreateCohort,
  useImportFHIRData,
  useImportREDCapData,
  useCohortGenomicSummary,
  useValidateCDISC,
  useBiomarkerAnalysis,
  useLinkGenomicAnalysis,
  type TrialStatus,
  type TrialPhase,
  type TrialFilters,
} from "@/lib/api/clinical-trials";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";

const TRIAL_STATUS_COLORS: Record<TrialStatus, string> = {
  planning: "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400",
  recruiting: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
  active: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
  paused: "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
  completed: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400",
  terminated: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
};

const PHASE_COLORS: Record<TrialPhase, string> = {
  preclinical: "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400",
  phase_1: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
  phase_1_2: "bg-indigo-100 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-400",
  phase_2: "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400",
  phase_2_3: "bg-violet-100 text-violet-700 dark:bg-violet-900/30 dark:text-violet-400",
  phase_3: "bg-pink-100 text-pink-700 dark:bg-pink-900/30 dark:text-pink-400",
  phase_4: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
};

type ViewMode = "list" | "detail" | "create";

export default function ClinicalTrialsPage() {
  const [view, setView] = useState<ViewMode>("list");
  const [selectedTrialId, setSelectedTrialId] = useState<string | null>(null);
  const [projectId] = useState("default");
  const [filters, setFilters] = useState<TrialFilters>({});

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          {view !== "list" && (
            <button
              onClick={() => {
                setView("list");
                setSelectedTrialId(null);
              }}
              className="flex items-center gap-1 text-xs text-accent-500 hover:text-accent-400 mb-2"
            >
              <ArrowLeft className="h-3 w-3" />
              Back
            </button>
          )}
          <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
            Clinical Trials
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            Manage trials, cohorts, data imports, and genomic biomarker analysis.
          </p>
        </div>
        {view === "list" && (
          <button
            onClick={() => setView("create")}
            className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-4 py-2 text-sm font-medium text-white hover:bg-accent-700"
          >
            <Plus className="h-4 w-4" />
            New Trial
          </button>
        )}
      </div>

      {view === "list" && (
        <TrialsList
          projectId={projectId}
          filters={filters}
          setFilters={setFilters}
          onSelect={(id) => {
            setSelectedTrialId(id);
            setView("detail");
          }}
        />
      )}
      {view === "create" && (
        <CreateTrialForm
          projectId={projectId}
          onComplete={() => setView("list")}
        />
      )}
      {view === "detail" && selectedTrialId && (
        <TrialDetail trialId={selectedTrialId} />
      )}
    </div>
  );
}

function TrialsList({
  projectId,
  filters,
  setFilters,
  onSelect,
}: {
  projectId: string;
  filters: TrialFilters;
  setFilters: React.Dispatch<React.SetStateAction<TrialFilters>>;
  onSelect: (id: string) => void;
}) {
  const { data: trials, isLoading } = useTrials(projectId, filters);

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading trials..." />;
  }

  return (
    <div>
      <div className="flex gap-3 mb-4">
        <select
          value={filters.status || ""}
          onChange={(e) =>
            setFilters((f) => ({
              ...f,
              status: (e.target.value as TrialStatus) || undefined,
            }))
          }
          className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
        >
          <option value="">All Statuses</option>
          <option value="planning">Planning</option>
          <option value="recruiting">Recruiting</option>
          <option value="active">Active</option>
          <option value="completed">Completed</option>
          <option value="terminated">Terminated</option>
        </select>
        <select
          value={filters.phase || ""}
          onChange={(e) =>
            setFilters((f) => ({
              ...f,
              phase: (e.target.value as TrialPhase) || undefined,
            }))
          }
          className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
        >
          <option value="">All Phases</option>
          <option value="preclinical">Preclinical</option>
          <option value="phase_1">Phase 1</option>
          <option value="phase_1_2">Phase 1/2</option>
          <option value="phase_2">Phase 2</option>
          <option value="phase_2_3">Phase 2/3</option>
          <option value="phase_3">Phase 3</option>
          <option value="phase_4">Phase 4</option>
        </select>
      </div>

      {!trials || trials.length === 0 ? (
        <EmptyState
          icon={Stethoscope}
          title="No clinical trials"
          description="Create a trial to start managing clinical data."
        />
      ) : (
        <div className="space-y-3">
          {trials.map((trial) => {
            const enrollPct =
              trial.enrollmentTarget > 0
                ? Math.round(
                    (trial.enrollmentCurrent / trial.enrollmentTarget) * 100
                  )
                : 0;
            return (
              <button
                key={trial.id}
                onClick={() => onSelect(trial.id)}
                className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4 text-left hover:border-accent-500/50 transition-colors"
              >
                <div className="flex items-start justify-between mb-2">
                  <div>
                    <h4 className="text-sm font-semibold text-[var(--dgr-text)]">
                      {trial.title}
                    </h4>
                    <p className="text-[10px] text-[var(--dgr-text-secondary)] mt-0.5">
                      {trial.nctId} | {trial.indication} | PI:{" "}
                      {trial.principalInvestigator}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-[10px] font-medium capitalize",
                        PHASE_COLORS[trial.phase]
                      )}
                    >
                      {trial.phase.replace("_", " ")}
                    </span>
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-[10px] font-medium capitalize",
                        TRIAL_STATUS_COLORS[trial.status]
                      )}
                    >
                      {trial.status}
                    </span>
                  </div>
                </div>
                <div className="flex items-center gap-4">
                  <div className="flex-1">
                    <div className="flex items-center justify-between text-[10px] text-[var(--dgr-text-secondary)] mb-1">
                      <span>
                        Enrollment: {trial.enrollmentCurrent} /{" "}
                        {trial.enrollmentTarget}
                      </span>
                      <span>{enrollPct}%</span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-surface-200 dark:bg-surface-700">
                      <div
                        className="h-2 rounded-full bg-accent-500 transition-all"
                        style={{ width: `${enrollPct}%` }}
                      />
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-1 max-w-xs">
                    {trial.biomarkerPanel.slice(0, 3).map((bm) => (
                      <span
                        key={bm}
                        className="rounded bg-purple-100 px-1.5 py-0.5 text-[9px] text-purple-700 dark:bg-purple-900/30 dark:text-purple-400"
                      >
                        {bm}
                      </span>
                    ))}
                    {trial.biomarkerPanel.length > 3 && (
                      <span className="text-[9px] text-[var(--dgr-text-secondary)]">
                        +{trial.biomarkerPanel.length - 3}
                      </span>
                    )}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

function CreateTrialForm({
  projectId,
  onComplete,
}: {
  projectId: string;
  onComplete: () => void;
}) {
  const createTrial = useCreateTrial();
  const [nctId, setNctId] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [phase, setPhase] = useState<TrialPhase>("phase_2");
  const [indication, setIndication] = useState("");
  const [sponsor, setSponsor] = useState("");
  const [pi, setPi] = useState("");
  const [enrollmentTarget, setEnrollmentTarget] = useState(100);
  const [biomarkerInput, setBiomarkerInput] = useState("");
  const [biomarkers, setBiomarkers] = useState<string[]>([]);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  const addBiomarker = useCallback(() => {
    const trimmed = biomarkerInput.trim();
    if (trimmed && !biomarkers.includes(trimmed)) {
      setBiomarkers((b) => [...b, trimmed]);
      setBiomarkerInput("");
    }
  }, [biomarkerInput, biomarkers]);

  const handleSubmit = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      createTrial.mutate(
        {
          projectId,
          nctId,
          title,
          description,
          phase,
          indication,
          sponsor,
          principalInvestigator: pi,
          enrollmentTarget,
          biomarkerPanel: biomarkers,
          startDate,
          estimatedEndDate: endDate,
        },
        { onSuccess: onComplete }
      );
    },
    [
      projectId, nctId, title, description, phase, indication, sponsor, pi,
      enrollmentTarget, biomarkers, startDate, endDate, createTrial, onComplete,
    ]
  );

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        Create Clinical Trial
      </h3>
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              NCT ID
            </label>
            <input
              type="text"
              value={nctId}
              onChange={(e) => setNctId(e.target.value)}
              required
              placeholder="NCT00000000"
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Phase
            </label>
            <select
              value={phase}
              onChange={(e) => setPhase(e.target.value as TrialPhase)}
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            >
              <option value="preclinical">Preclinical</option>
              <option value="phase_1">Phase 1</option>
              <option value="phase_1_2">Phase 1/2</option>
              <option value="phase_2">Phase 2</option>
              <option value="phase_2_3">Phase 2/3</option>
              <option value="phase_3">Phase 3</option>
              <option value="phase_4">Phase 4</option>
            </select>
          </div>
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Title
            </label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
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
              Indication
            </label>
            <input
              type="text"
              value={indication}
              onChange={(e) => setIndication(e.target.value)}
              required
              placeholder="Non-small cell lung cancer"
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Sponsor
            </label>
            <input
              type="text"
              value={sponsor}
              onChange={(e) => setSponsor(e.target.value)}
              required
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Principal Investigator
            </label>
            <input
              type="text"
              value={pi}
              onChange={(e) => setPi(e.target.value)}
              required
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Enrollment Target
            </label>
            <input
              type="number"
              value={enrollmentTarget}
              onChange={(e) => setEnrollmentTarget(Number(e.target.value))}
              min={1}
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Start Date
            </label>
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              required
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
              Estimated End Date
            </label>
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              required
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
          </div>
        </div>

        {/* Biomarker panel */}
        <div>
          <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
            Biomarker Panel
          </label>
          <div className="flex gap-2 mb-2">
            <input
              type="text"
              value={biomarkerInput}
              onChange={(e) => setBiomarkerInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addBiomarker())}
              placeholder="EGFR, KRAS, PD-L1..."
              className="flex-1 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            />
            <button
              type="button"
              onClick={addBiomarker}
              className="rounded-lg bg-primary-700 px-3 py-2 text-xs font-medium text-white hover:bg-primary-600"
            >
              Add
            </button>
          </div>
          {biomarkers.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {biomarkers.map((bm) => (
                <span
                  key={bm}
                  className="flex items-center gap-1 rounded-full bg-purple-100 px-2.5 py-0.5 text-xs text-purple-700 dark:bg-purple-900/30 dark:text-purple-400"
                >
                  {bm}
                  <button
                    type="button"
                    onClick={() =>
                      setBiomarkers((b) => b.filter((x) => x !== bm))
                    }
                    className="hover:text-purple-900"
                  >
                    <XCircle className="h-3 w-3" />
                  </button>
                </span>
              ))}
            </div>
          )}
        </div>

        <div className="flex items-center gap-3">
          <button
            type="submit"
            disabled={createTrial.isPending}
            className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
          >
            {createTrial.isPending && (
              <Loader2 className="h-4 w-4 animate-spin" />
            )}
            Create Trial
          </button>
          {createTrial.isError && (
            <span className="text-xs text-red-500">
              Failed to create trial.
            </span>
          )}
        </div>
      </form>
    </div>
  );
}

function TrialDetail({ trialId }: { trialId: string }) {
  const { data: trial, isLoading } = useTrial(trialId);
  const { data: cohorts } = useCohorts(trialId);
  const { data: biomarkerData } = useBiomarkerAnalysis(trialId);
  const cdiscValidation = useValidateCDISC(trialId);
  const [selectedCohortId, setSelectedCohortId] = useState<string | null>(null);
  const [showCohortForm, setShowCohortForm] = useState(false);
  const [showFHIR, setShowFHIR] = useState(false);
  const [showREDCap, setShowREDCap] = useState(false);

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading trial..." />;
  }

  if (!trial) {
    return (
      <EmptyState
        icon={Stethoscope}
        title="Trial not found"
        description="The requested clinical trial could not be found."
      />
    );
  }

  const enrollPct =
    trial.enrollmentTarget > 0
      ? Math.round(
          (trial.enrollmentCurrent / trial.enrollmentTarget) * 100
        )
      : 0;

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
        <div className="flex items-start justify-between mb-4">
          <div>
            <h3 className="text-lg font-semibold text-[var(--dgr-text)]">
              {trial.title}
            </h3>
            <p className="text-xs text-[var(--dgr-text-secondary)] mt-1">
              {trial.nctId} | {trial.indication}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span
              className={cn(
                "rounded-full px-2.5 py-0.5 text-xs font-medium capitalize",
                PHASE_COLORS[trial.phase]
              )}
            >
              {trial.phase.replace("_", " ")}
            </span>
            <span
              className={cn(
                "rounded-full px-2.5 py-0.5 text-xs font-medium capitalize",
                TRIAL_STATUS_COLORS[trial.status]
              )}
            >
              {trial.status}
            </span>
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-4 mb-4">
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Sponsor
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              {trial.sponsor}
            </p>
          </div>
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">PI</p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              {trial.principalInvestigator}
            </p>
          </div>
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Enrollment
            </p>
            <p className="text-xs font-medium text-[var(--dgr-text)]">
              {trial.enrollmentCurrent} / {trial.enrollmentTarget}
            </p>
            <div className="mt-1 h-1.5 w-full rounded-full bg-surface-200 dark:bg-surface-700">
              <div
                className="h-1.5 rounded-full bg-accent-500 transition-all"
                style={{ width: `${enrollPct}%` }}
              />
            </div>
          </div>
          <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
            <p className="text-[10px] text-[var(--dgr-text-secondary)]">
              Timeline
            </p>
            <p className="text-xs text-[var(--dgr-text)]">
              {formatDate(trial.startDate)} - {formatDate(trial.estimatedEndDate)}
            </p>
          </div>
        </div>

        {trial.biomarkerPanel.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {trial.biomarkerPanel.map((bm) => (
              <span
                key={bm}
                className="rounded-full bg-purple-100 px-2.5 py-0.5 text-xs text-purple-700 dark:bg-purple-900/30 dark:text-purple-400"
              >
                {bm}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Cohort Management */}
      <CohortSection
        trialId={trialId}
        cohorts={cohorts || []}
        showForm={showCohortForm}
        setShowForm={setShowCohortForm}
        selectedCohortId={selectedCohortId}
        setSelectedCohortId={setSelectedCohortId}
      />

      {/* Data Import */}
      <DataImportSection
        trialId={trialId}
        showFHIR={showFHIR}
        setShowFHIR={setShowFHIR}
        showREDCap={showREDCap}
        setShowREDCap={setShowREDCap}
      />

      {/* Genomic Summary per selected cohort */}
      {selectedCohortId && (
        <CohortGenomicSummarySection
          trialId={trialId}
          cohortId={selectedCohortId}
        />
      )}

      {/* CDISC Validation */}
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)]">
            <ClipboardCheck className="inline h-4 w-4 mr-1.5" />
            CDISC Validation
          </h3>
          <button
            onClick={() => cdiscValidation.refetch()}
            disabled={cdiscValidation.isFetching}
            className="flex items-center gap-1 rounded-lg bg-primary-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-600 disabled:opacity-50"
          >
            {cdiscValidation.isFetching ? (
              <Loader2 className="h-3 w-3 animate-spin" />
            ) : (
              <ClipboardCheck className="h-3 w-3" />
            )}
            Validate
          </button>
        </div>

        {cdiscValidation.data && (
          <div className="space-y-3 animate-fade-in">
            <div className="flex items-center gap-3">
              {cdiscValidation.data.overallStatus === "pass" ? (
                <CheckCircle2 className="h-5 w-5 text-green-500" />
              ) : cdiscValidation.data.overallStatus === "warning" ? (
                <AlertTriangle className="h-5 w-5 text-yellow-500" />
              ) : (
                <XCircle className="h-5 w-5 text-red-500" />
              )}
              <span className="text-sm font-medium text-[var(--dgr-text)] capitalize">
                {cdiscValidation.data.overallStatus} ({cdiscValidation.data.standard})
              </span>
              <span className="text-xs text-[var(--dgr-text-secondary)]">
                {cdiscValidation.data.passed} passed, {cdiscValidation.data.warnings} warnings,{" "}
                {cdiscValidation.data.errors} errors of {cdiscValidation.data.totalChecks} checks
              </span>
            </div>

            {cdiscValidation.data.results.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[var(--dgr-border)]">
                      <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                        Rule
                      </th>
                      <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                        Domain
                      </th>
                      <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                        Severity
                      </th>
                      <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                        Message
                      </th>
                      <th className="pb-1 text-right font-medium text-[var(--dgr-text-secondary)]">
                        Records
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {cdiscValidation.data.results.slice(0, 20).map((r, i) => (
                      <tr
                        key={i}
                        className="border-b border-[var(--dgr-border)] last:border-0"
                      >
                        <td className="py-1.5 pr-3 font-mono text-[var(--dgr-text)]">
                          {r.ruleId}
                        </td>
                        <td className="py-1.5 pr-3 text-[var(--dgr-text)]">
                          {r.domain}.{r.variable}
                        </td>
                        <td className="py-1.5 pr-3">
                          <span
                            className={cn(
                              "rounded-full px-2 py-0.5 text-[10px] font-medium capitalize",
                              r.severity === "error"
                                ? "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400"
                                : r.severity === "warning"
                                  ? "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400"
                                  : "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400"
                            )}
                          >
                            {r.severity}
                          </span>
                        </td>
                        <td className="py-1.5 pr-3 text-[var(--dgr-text-secondary)] max-w-xs truncate">
                          {r.message}
                        </td>
                        <td className="py-1.5 text-right text-[var(--dgr-text)]">
                          {r.recordCount}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Biomarker Analysis */}
      {biomarkerData && <BiomarkerSection data={biomarkerData} />}

      {/* Link Genomic Analysis */}
      <LinkAnalysisSection trialId={trialId} />
    </div>
  );
}

function CohortSection({
  trialId,
  cohorts,
  showForm,
  setShowForm,
  selectedCohortId,
  setSelectedCohortId,
}: {
  trialId: string;
  cohorts: { id: string; name: string; description: string; criteria: string; targetSize: number; currentSize: number; arm: string; genomicSummaryAvailable: boolean; createdAt: string; updatedAt: string }[];
  showForm: boolean;
  setShowForm: (v: boolean) => void;
  selectedCohortId: string | null;
  setSelectedCohortId: (v: string | null) => void;
}) {
  const createCohort = useCreateCohort();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [criteria, setCriteria] = useState("");
  const [targetSize, setTargetSize] = useState(50);
  const [arm, setArm] = useState("");

  const handleCreate = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      createCohort.mutate(
        { trialId, name, description, criteria, targetSize, arm },
        {
          onSuccess: () => {
            setShowForm(false);
            setName("");
            setDescription("");
            setCriteria("");
            setTargetSize(50);
            setArm("");
          },
        }
      );
    },
    [trialId, name, description, criteria, targetSize, arm, createCohort, setShowForm]
  );

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-semibold text-[var(--dgr-text)]">
          <Users className="inline h-4 w-4 mr-1.5" />
          Cohorts
        </h3>
        <button
          onClick={() => setShowForm(!showForm)}
          className="flex items-center gap-1 rounded-lg bg-primary-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-600"
        >
          <Plus className="h-3 w-3" />
          Add Cohort
        </button>
      </div>

      {showForm && (
        <form
          onSubmit={handleCreate}
          className="mb-4 grid gap-3 sm:grid-cols-3 rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 animate-fade-in"
        >
          <input type="text" value={name} onChange={(e) => setName(e.target.value)} required placeholder="Cohort Name" className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
          <input type="text" value={criteria} onChange={(e) => setCriteria(e.target.value)} required placeholder="Eligibility Criteria" className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
          <input type="text" value={arm} onChange={(e) => setArm(e.target.value)} required placeholder="Treatment Arm" className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
          <input type="number" value={targetSize} onChange={(e) => setTargetSize(Number(e.target.value))} min={1} placeholder="Target Size" className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
          <textarea value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Description" rows={1} className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
          <button type="submit" disabled={createCohort.isPending} className="rounded-lg bg-accent-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-accent-700 disabled:opacity-50">
            {createCohort.isPending ? "Creating..." : "Create"}
          </button>
        </form>
      )}

      {cohorts.length === 0 ? (
        <p className="text-xs text-[var(--dgr-text-secondary)]">
          No cohorts defined yet.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-[var(--dgr-border)]">
                <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Name</th>
                <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Arm</th>
                <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Criteria</th>
                <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">Size</th>
                <th className="pb-2 text-center font-medium text-[var(--dgr-text-secondary)]">Genomics</th>
              </tr>
            </thead>
            <tbody>
              {cohorts.map((cohort) => (
                <tr
                  key={cohort.id}
                  onClick={() => setSelectedCohortId(cohort.id === selectedCohortId ? null : cohort.id)}
                  className={cn(
                    "border-b border-[var(--dgr-border)] last:border-0 cursor-pointer hover:bg-surface-100 dark:hover:bg-surface-800",
                    cohort.id === selectedCohortId && "bg-accent-50 dark:bg-accent-900/10"
                  )}
                >
                  <td className="py-2 pr-3 font-medium text-[var(--dgr-text)]">{cohort.name}</td>
                  <td className="py-2 pr-3 text-[var(--dgr-text)]">{cohort.arm}</td>
                  <td className="py-2 pr-3 text-[var(--dgr-text-secondary)] max-w-xs truncate">{cohort.criteria}</td>
                  <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">{cohort.currentSize}/{cohort.targetSize}</td>
                  <td className="py-2 text-center">
                    {cohort.genomicSummaryAvailable ? (
                      <Dna className="inline h-3.5 w-3.5 text-green-500" />
                    ) : (
                      <span className="text-[10px] text-[var(--dgr-text-secondary)]">N/A</span>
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

function DataImportSection({
  trialId,
  showFHIR,
  setShowFHIR,
  showREDCap,
  setShowREDCap,
}: {
  trialId: string;
  showFHIR: boolean;
  setShowFHIR: (v: boolean) => void;
  showREDCap: boolean;
  setShowREDCap: (v: boolean) => void;
}) {
  const importFHIR = useImportFHIRData();
  const importREDCap = useImportREDCapData();

  const [fhirUrl, setFhirUrl] = useState("");
  const [fhirResourceTypes, setFhirResourceTypes] = useState("Patient,Observation,Condition");
  const [fhirPatientFilter, setFhirPatientFilter] = useState("");

  const [redcapUrl, setRedcapUrl] = useState("");
  const [redcapToken, setRedcapToken] = useState("");
  const [redcapForms, setRedcapForms] = useState("");

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <FileUp className="inline h-4 w-4 mr-1.5" />
        Data Import
      </h3>

      <div className="flex gap-3 mb-4">
        <button
          onClick={() => { setShowFHIR(!showFHIR); setShowREDCap(false); }}
          className={cn(
            "rounded-lg px-3 py-1.5 text-xs font-medium transition-colors",
            showFHIR ? "bg-accent-600 text-white" : "border border-[var(--dgr-border)] text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
          )}
        >
          FHIR Import
        </button>
        <button
          onClick={() => { setShowREDCap(!showREDCap); setShowFHIR(false); }}
          className={cn(
            "rounded-lg px-3 py-1.5 text-xs font-medium transition-colors",
            showREDCap ? "bg-accent-600 text-white" : "border border-[var(--dgr-border)] text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
          )}
        >
          REDCap Import
        </button>
      </div>

      {showFHIR && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            importFHIR.mutate({
              trialId,
              fhirServerUrl: fhirUrl,
              resourceTypes: fhirResourceTypes.split(",").map((s) => s.trim()),
              patientFilter: fhirPatientFilter,
            });
          }}
          className="space-y-3 animate-fade-in"
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">FHIR Server URL</label>
              <input type="url" value={fhirUrl} onChange={(e) => setFhirUrl(e.target.value)} required placeholder="https://fhir-server.example.com/fhir" className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">Resource Types (comma-separated)</label>
              <input type="text" value={fhirResourceTypes} onChange={(e) => setFhirResourceTypes(e.target.value)} className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">Patient Filter</label>
              <input type="text" value={fhirPatientFilter} onChange={(e) => setFhirPatientFilter(e.target.value)} placeholder="Active patients in trial" className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
            </div>
          </div>
          <button type="submit" disabled={importFHIR.isPending} className="flex items-center gap-1 rounded-lg bg-accent-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-accent-700 disabled:opacity-50">
            {importFHIR.isPending && <Loader2 className="h-3 w-3 animate-spin" />}
            Import FHIR Data
          </button>
          {importFHIR.data && (
            <div className={cn("rounded-lg p-3 text-xs", importFHIR.data.status === "completed" ? "bg-green-50 text-green-700 dark:bg-green-900/20 dark:text-green-400" : "bg-yellow-50 text-yellow-700 dark:bg-yellow-900/20 dark:text-yellow-400")}>
              Imported {importFHIR.data.importedResources}/{importFHIR.data.totalResources} resources ({importFHIR.data.status})
            </div>
          )}
        </form>
      )}

      {showREDCap && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            importREDCap.mutate({
              trialId,
              redcapUrl,
              apiToken: redcapToken,
              forms: redcapForms.split(",").map((s) => s.trim()),
            });
          }}
          className="space-y-3 animate-fade-in"
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">REDCap URL</label>
              <input type="url" value={redcapUrl} onChange={(e) => setRedcapUrl(e.target.value)} required placeholder="https://redcap.example.com/api/" className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
            </div>
            <div>
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">API Token</label>
              <input type="password" value={redcapToken} onChange={(e) => setRedcapToken(e.target.value)} required className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
            </div>
            <div className="sm:col-span-2">
              <label className="mb-1 block text-[10px] text-[var(--dgr-text-secondary)]">Forms (comma-separated)</label>
              <input type="text" value={redcapForms} onChange={(e) => setRedcapForms(e.target.value)} placeholder="demographics,lab_results,genomics" className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500" />
            </div>
          </div>
          <button type="submit" disabled={importREDCap.isPending} className="flex items-center gap-1 rounded-lg bg-accent-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-accent-700 disabled:opacity-50">
            {importREDCap.isPending && <Loader2 className="h-3 w-3 animate-spin" />}
            Import REDCap Data
          </button>
          {importREDCap.data && (
            <div className={cn("rounded-lg p-3 text-xs", importREDCap.data.status === "completed" ? "bg-green-50 text-green-700 dark:bg-green-900/20 dark:text-green-400" : "bg-yellow-50 text-yellow-700 dark:bg-yellow-900/20 dark:text-yellow-400")}>
              Imported {importREDCap.data.importedRecords}/{importREDCap.data.totalRecords} records ({importREDCap.data.status})
            </div>
          )}
        </form>
      )}
    </div>
  );
}

function CohortGenomicSummarySection({
  trialId,
  cohortId,
}: {
  trialId: string;
  cohortId: string;
}) {
  const { data: summary, isLoading } = useCohortGenomicSummary(trialId, cohortId);

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading genomic summary..." />;
  }

  if (!summary) return null;

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5 animate-fade-in">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <Dna className="inline h-4 w-4 mr-1.5" />
        Genomic Summary: {summary.cohortName} ({summary.sampleCount} samples)
      </h3>

      <div className="grid gap-4 sm:grid-cols-2">
        {/* Top Mutated Genes */}
        <div>
          <p className="text-xs font-medium text-[var(--dgr-text)] mb-2">
            Top Mutated Genes
          </p>
          <div className="space-y-1.5">
            {summary.topMutatedGenes.slice(0, 10).map((gene) => (
              <div key={gene.gene} className="flex items-center justify-between text-xs">
                <span className="font-medium text-[var(--dgr-text)]">{gene.gene}</span>
                <div className="flex items-center gap-2">
                  <div className="w-24 h-2 rounded-full bg-surface-200 dark:bg-surface-700">
                    <div className="h-2 rounded-full bg-red-500" style={{ width: `${gene.frequency * 100}%` }} />
                  </div>
                  <span className="text-[10px] text-[var(--dgr-text-secondary)] w-12 text-right">
                    {(gene.frequency * 100).toFixed(1)}%
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Mutational Burden */}
        <div>
          <p className="text-xs font-medium text-[var(--dgr-text)] mb-2">
            Mutational Burden (TMB)
          </p>
          <div className="grid grid-cols-2 gap-2">
            <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-2 text-center">
              <p className="text-[9px] text-[var(--dgr-text-secondary)]">Mean</p>
              <p className="text-sm font-bold text-[var(--dgr-text)]">{summary.mutationalBurden.mean.toFixed(1)}</p>
            </div>
            <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-2 text-center">
              <p className="text-[9px] text-[var(--dgr-text-secondary)]">Median</p>
              <p className="text-sm font-bold text-[var(--dgr-text)]">{summary.mutationalBurden.median.toFixed(1)}</p>
            </div>
          </div>

          {/* Biomarker Status */}
          {summary.biomarkerStatus.length > 0 && (
            <div className="mt-3">
              <p className="text-xs font-medium text-[var(--dgr-text)] mb-2">
                Biomarker Status
              </p>
              {summary.biomarkerStatus.map((bm) => (
                <div key={bm.biomarker} className="flex items-center justify-between text-xs mb-1">
                  <span className="text-[var(--dgr-text)]">{bm.biomarker}</span>
                  <div className="flex gap-2 text-[10px]">
                    <span className="text-green-600">+{bm.positive}</span>
                    <span className="text-red-600">-{bm.negative}</span>
                    <span className="text-surface-400">?{bm.unknown}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Pathway Enrichment */}
      {summary.pathwayEnrichment.length > 0 && (
        <div className="mt-4">
          <p className="text-xs font-medium text-[var(--dgr-text)] mb-2">
            Enriched Pathways
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--dgr-border)]">
                  <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Pathway</th>
                  <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">Score</th>
                  <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">p-adj</th>
                  <th className="pb-1 text-left font-medium text-[var(--dgr-text-secondary)]">Genes</th>
                </tr>
              </thead>
              <tbody>
                {summary.pathwayEnrichment.slice(0, 8).map((pw) => (
                  <tr key={pw.pathway} className="border-b border-[var(--dgr-border)] last:border-0">
                    <td className="py-1.5 pr-3 text-[var(--dgr-text)]">{pw.pathway}</td>
                    <td className="py-1.5 pr-3 text-right text-[var(--dgr-text)]">{pw.enrichmentScore.toFixed(2)}</td>
                    <td className="py-1.5 pr-3 text-right text-[var(--dgr-text)]">{pw.adjustedPValue.toExponential(2)}</td>
                    <td className="py-1.5 text-[var(--dgr-text-secondary)]">{pw.genesInvolved.slice(0, 4).join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

function BiomarkerSection({
  data,
}: {
  data: { trialId: string; biomarkers: { name: string; type: string; predictiveValue: number; prognosticValue: number; prevalence: number; hazardRatio: number | null; pValue: number | null; cohortBreakdown: { cohortName: string; positive: number; negative: number; responseRate: number | null }[] }[]; stratificationRecommendations: { biomarker: string; recommendation: string; evidence: string; confidence: number }[] };
}) {
  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <BarChart3 className="inline h-4 w-4 mr-1.5" />
        Biomarker Analysis
      </h3>

      <div className="overflow-x-auto mb-4">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-[var(--dgr-border)]">
              <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Biomarker</th>
              <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Type</th>
              <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">Predictive</th>
              <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">Prognostic</th>
              <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">Prevalence</th>
              <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">HR</th>
              <th className="pb-2 text-right font-medium text-[var(--dgr-text-secondary)]">p-value</th>
            </tr>
          </thead>
          <tbody>
            {data.biomarkers.map((bm) => (
              <tr key={bm.name} className="border-b border-[var(--dgr-border)] last:border-0">
                <td className="py-2 pr-3 font-medium text-[var(--dgr-text)]">{bm.name}</td>
                <td className="py-2 pr-3">
                  <span className="rounded bg-surface-100 px-1.5 py-0.5 text-[10px] text-[var(--dgr-text)] dark:bg-surface-800 capitalize">{bm.type}</span>
                </td>
                <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">{(bm.predictiveValue * 100).toFixed(0)}%</td>
                <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">{(bm.prognosticValue * 100).toFixed(0)}%</td>
                <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">{(bm.prevalence * 100).toFixed(1)}%</td>
                <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">{bm.hazardRatio?.toFixed(2) ?? "N/A"}</td>
                <td className="py-2 text-right text-[var(--dgr-text)]">{bm.pValue?.toExponential(2) ?? "N/A"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {data.stratificationRecommendations.length > 0 && (
        <div>
          <p className="text-xs font-medium text-[var(--dgr-text)] mb-2">
            Stratification Recommendations
          </p>
          <div className="space-y-2">
            {data.stratificationRecommendations.map((rec) => (
              <div key={rec.biomarker} className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
                <div className="flex items-center justify-between mb-1">
                  <span className="text-xs font-medium text-[var(--dgr-text)]">{rec.biomarker}</span>
                  <span className="text-[10px] text-[var(--dgr-text-secondary)]">Confidence: {(rec.confidence * 100).toFixed(0)}%</span>
                </div>
                <p className="text-[10px] text-[var(--dgr-text)]">{rec.recommendation}</p>
                <p className="text-[10px] text-[var(--dgr-text-secondary)] mt-0.5">{rec.evidence}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function LinkAnalysisSection({ trialId }: { trialId: string }) {
  const linkAnalysis = useLinkGenomicAnalysis();
  const [analysisId, setAnalysisId] = useState("");

  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
      <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
        <Link2 className="inline h-4 w-4 mr-1.5" />
        Link Genomic Analysis
      </h3>
      <div className="flex gap-2">
        <input
          type="text"
          value={analysisId}
          onChange={(e) => setAnalysisId(e.target.value)}
          placeholder="Analysis ID"
          className="flex-1 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
        />
        <button
          onClick={() => linkAnalysis.mutate({ trialId, analysisId })}
          disabled={!analysisId || linkAnalysis.isPending}
          className="rounded-lg bg-primary-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-600 disabled:opacity-50"
        >
          {linkAnalysis.isPending ? "Linking..." : "Link"}
        </button>
      </div>
      {linkAnalysis.isSuccess && (
        <p className="mt-2 text-xs text-green-600 dark:text-green-400">
          Analysis linked successfully.
        </p>
      )}
    </div>
  );
}
