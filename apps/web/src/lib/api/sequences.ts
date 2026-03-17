import { useMutation } from "@tanstack/react-query";
import { apiClient } from "./client";

export interface SequenceSearchResult {
  accession: string;
  name: string;
  organism: string;
  score: number;
  eValue: number;
  identityPercent: number;
  alignmentLength: number;
  sequenceLength: number;
}

export interface BlastResult {
  query: string;
  subject: string;
  queryStart: number;
  queryEnd: number;
  subjectStart: number;
  subjectEnd: number;
  alignmentString: string;
  score: number;
  eValue: number;
  identityPercent: number;
  gapsPercent: number;
  accession: string;
  name: string;
  organism: string;
}

export interface SequenceAnnotation {
  sequenceLength: number;
  molecularWeight: number;
  isoelectricPoint: number;
  sequenceType: "dna" | "rna" | "protein";
  composition: Record<string, { count: number; percent: number }>;
  gcContent?: number;
  extinctionCoefficient?: number;
  instabilityIndex?: number;
  gravy?: number;
}

export interface SearchRequest {
  sequence: string;
  database?: string;
  maxResults?: number;
}

export interface BlastRequest {
  sequence: string;
  program?: "blastn" | "blastp" | "blastx" | "tblastn" | "tblastx";
  database?: string;
  eValueThreshold?: number;
  maxResults?: number;
}

export interface AnnotationRequest {
  sequence: string;
}

export function useSequenceSearch() {
  return useMutation({
    mutationFn: (data: SearchRequest) =>
      apiClient.post<SequenceSearchResult[]>(
        "/api/v1/sequences/search",
        data
      ),
  });
}

export function useBlastSearch() {
  return useMutation({
    mutationFn: (data: BlastRequest) =>
      apiClient.post<BlastResult[]>("/api/v1/sequences/blast", data),
  });
}

export function useSequenceAnnotation() {
  return useMutation({
    mutationFn: (data: AnnotationRequest) =>
      apiClient.post<SequenceAnnotation>(
        "/api/v1/sequences/annotate",
        data
      ),
  });
}
