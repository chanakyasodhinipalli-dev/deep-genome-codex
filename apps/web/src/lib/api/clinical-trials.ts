import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export type TrialPhase = "preclinical" | "phase_1" | "phase_1_2" | "phase_2" | "phase_2_3" | "phase_3" | "phase_4";

export type TrialStatus =
  | "planning"
  | "recruiting"
  | "active"
  | "paused"
  | "completed"
  | "terminated";

export interface ClinicalTrial {
  id: string;
  projectId: string;
  nctId: string;
  title: string;
  description: string;
  phase: TrialPhase;
  status: TrialStatus;
  indication: string;
  sponsor: string;
  principalInvestigator: string;
  enrollmentTarget: number;
  enrollmentCurrent: number;
  biomarkerPanel: string[];
  startDate: string;
  estimatedEndDate: string;
  actualEndDate: string | null;
  linkedAnalysisIds: string[];
  createdBy: string;
  createdAt: string;
  updatedAt: string;
}

export interface TrialFilters {
  status?: TrialStatus;
  phase?: TrialPhase;
  search?: string;
}

export interface Cohort {
  id: string;
  trialId: string;
  name: string;
  description: string;
  criteria: string;
  targetSize: number;
  currentSize: number;
  arm: string;
  genomicSummaryAvailable: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface FHIRImportResult {
  trialId: string;
  importId: string;
  status: "completed" | "partial" | "failed";
  totalResources: number;
  importedResources: number;
  failedResources: number;
  resourceTypes: {
    type: string;
    count: number;
    imported: number;
    failed: number;
  }[];
  errors: string[];
  warnings: string[];
  importedAt: string;
}

export interface REDCapImportResult {
  trialId: string;
  importId: string;
  status: "completed" | "partial" | "failed";
  totalRecords: number;
  importedRecords: number;
  failedRecords: number;
  forms: {
    formName: string;
    recordCount: number;
    imported: number;
    failed: number;
  }[];
  errors: string[];
  warnings: string[];
  importedAt: string;
}

export interface CohortGenomicSummary {
  cohortId: string;
  cohortName: string;
  sampleCount: number;
  topMutatedGenes: {
    gene: string;
    mutationCount: number;
    frequency: number;
    variantTypes: Record<string, number>;
  }[];
  mutationalBurden: {
    mean: number;
    median: number;
    min: number;
    max: number;
    distribution: { bin: string; count: number }[];
  };
  copyNumberAlterations: {
    gene: string;
    amplifications: number;
    deletions: number;
  }[];
  pathwayEnrichment: {
    pathway: string;
    pValue: number;
    adjustedPValue: number;
    enrichmentScore: number;
    genesInvolved: string[];
  }[];
  biomarkerStatus: {
    biomarker: string;
    positive: number;
    negative: number;
    unknown: number;
  }[];
}

export interface CDISCValidation {
  trialId: string;
  standard: "SDTM" | "ADaM" | "SEND";
  validatedAt: string;
  overallStatus: "pass" | "warning" | "fail";
  totalChecks: number;
  passed: number;
  warnings: number;
  errors: number;
  results: {
    ruleId: string;
    domain: string;
    variable: string;
    severity: "error" | "warning" | "info";
    message: string;
    recordCount: number;
  }[];
}

export interface BiomarkerAnalysis {
  trialId: string;
  biomarkers: {
    name: string;
    type: "genomic" | "proteomic" | "metabolomic" | "imaging";
    predictiveValue: number;
    prognosticValue: number;
    prevalence: number;
    hazardRatio: number | null;
    confidenceInterval: [number, number] | null;
    pValue: number | null;
    cohortBreakdown: {
      cohortName: string;
      positive: number;
      negative: number;
      responseRate: number | null;
    }[];
  }[];
  stratificationRecommendations: {
    biomarker: string;
    recommendation: string;
    evidence: string;
    confidence: number;
  }[];
}

export function useCreateTrial() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: {
      projectId: string;
      nctId: string;
      title: string;
      description: string;
      phase: TrialPhase;
      indication: string;
      sponsor: string;
      principalInvestigator: string;
      enrollmentTarget: number;
      biomarkerPanel: string[];
      startDate: string;
      estimatedEndDate: string;
    }) => apiClient.post<ClinicalTrial>("/api/v1/clinical-trials", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["clinical-trials"] });
    },
  });
}

export function useTrials(projectId: string, filters?: TrialFilters) {
  const params = new URLSearchParams();
  params.set("project_id", projectId);
  if (filters?.status) params.set("status", filters.status);
  if (filters?.phase) params.set("phase", filters.phase);
  if (filters?.search) params.set("search", filters.search);
  const qs = params.toString();

  return useQuery({
    queryKey: ["clinical-trials", projectId, filters],
    queryFn: () =>
      apiClient.get<ClinicalTrial[]>(`/api/v1/clinical-trials?${qs}`),
    enabled: !!projectId,
  });
}

export function useTrial(trialId: string | undefined) {
  return useQuery({
    queryKey: ["clinical-trial", trialId],
    queryFn: () =>
      apiClient.get<ClinicalTrial>(`/api/v1/clinical-trials/${trialId}`),
    enabled: !!trialId,
  });
}

export function useUpdateTrial() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      trialId,
      ...data
    }: {
      trialId: string;
      status?: TrialStatus;
      enrollmentCurrent?: number;
      biomarkerPanel?: string[];
      estimatedEndDate?: string;
      description?: string;
    }) =>
      apiClient.put<ClinicalTrial>(
        `/api/v1/clinical-trials/${trialId}`,
        data
      ),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["clinical-trials"] });
      queryClient.invalidateQueries({
        queryKey: ["clinical-trial", variables.trialId],
      });
    },
  });
}

export function useCreateCohort() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      trialId,
      ...data
    }: {
      trialId: string;
      name: string;
      description: string;
      criteria: string;
      targetSize: number;
      arm: string;
    }) =>
      apiClient.post<Cohort>(
        `/api/v1/clinical-trials/${trialId}/cohorts`,
        data
      ),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["clinical-trial-cohorts", variables.trialId],
      });
    },
  });
}

export function useCohorts(trialId: string | undefined) {
  return useQuery({
    queryKey: ["clinical-trial-cohorts", trialId],
    queryFn: () =>
      apiClient.get<Cohort[]>(
        `/api/v1/clinical-trials/${trialId}/cohorts`
      ),
    enabled: !!trialId,
  });
}

export function useImportFHIRData() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      trialId,
      ...data
    }: {
      trialId: string;
      fhirServerUrl: string;
      resourceTypes: string[];
      patientFilter: string;
      authToken?: string;
    }) =>
      apiClient.post<FHIRImportResult>(
        `/api/v1/clinical-trials/${trialId}/import/fhir`,
        data
      ),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["clinical-trial", variables.trialId],
      });
    },
  });
}

export function useImportREDCapData() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      trialId,
      ...data
    }: {
      trialId: string;
      redcapUrl: string;
      apiToken: string;
      forms: string[];
      filterLogic?: string;
    }) =>
      apiClient.post<REDCapImportResult>(
        `/api/v1/clinical-trials/${trialId}/import/redcap`,
        data
      ),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["clinical-trial", variables.trialId],
      });
    },
  });
}

export function useCohortGenomicSummary(
  trialId: string | undefined,
  cohortId: string | undefined
) {
  return useQuery({
    queryKey: ["cohort-genomic-summary", trialId, cohortId],
    queryFn: () =>
      apiClient.get<CohortGenomicSummary>(
        `/api/v1/clinical-trials/${trialId}/cohorts/${cohortId}/genomic-summary`
      ),
    enabled: !!trialId && !!cohortId,
  });
}

export function useValidateCDISC(trialId: string | undefined) {
  return useQuery({
    queryKey: ["cdisc-validation", trialId],
    queryFn: () =>
      apiClient.get<CDISCValidation>(
        `/api/v1/clinical-trials/${trialId}/validate-cdisc`
      ),
    enabled: false,
  });
}

export function useBiomarkerAnalysis(trialId: string | undefined) {
  return useQuery({
    queryKey: ["biomarker-analysis", trialId],
    queryFn: () =>
      apiClient.get<BiomarkerAnalysis>(
        `/api/v1/clinical-trials/${trialId}/biomarker-analysis`
      ),
    enabled: !!trialId,
  });
}

export function useLinkGenomicAnalysis() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      trialId,
      analysisId,
    }: {
      trialId: string;
      analysisId: string;
    }) =>
      apiClient.post<ClinicalTrial>(
        `/api/v1/clinical-trials/${trialId}/link-analysis`,
        { analysisId }
      ),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["clinical-trial", variables.trialId],
      });
    },
  });
}
