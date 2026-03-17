"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Search, Zap, FileText, Dna, Sparkles } from "lucide-react";
import { SequenceInput } from "@/components/sequence/SequenceInput";
import { ResultsPanel } from "@/components/sequence/ResultsPanel";
import {
  useSequenceSearch,
  useBlastSearch,
  useSequenceAnnotation,
  type SequenceSearchResult,
  type BlastResult,
  type SequenceAnnotation,
} from "@/lib/api/sequences";
import { useCreateWorkflow } from "@/lib/api/workflows";
import { useProjects } from "@/lib/api/projects";
import { Spinner } from "@/components/shared/LoadingScreen";

export default function SequencePage() {
  const router = useRouter();
  const [sequence, setSequence] = useState("");
  const [searchResults, setSearchResults] = useState<
    SequenceSearchResult[] | null
  >(null);
  const [blastResults, setBlastResults] = useState<BlastResult[] | null>(null);
  const [annotation, setAnnotation] = useState<SequenceAnnotation | null>(null);

  const sequenceSearch = useSequenceSearch();
  const blastSearch = useBlastSearch();
  const sequenceAnnotation = useSequenceAnnotation();
  const createWorkflow = useCreateWorkflow();
  const { data: projects } = useProjects();

  const handleFullAnalysis = async () => {
    if (!sequence.trim() || !projects?.length) return;
    const result = await createWorkflow.mutateAsync({
      project_id: projects[0].id,
      question: `Analyze the following protein sequence: identify similar proteins via BLAST, predict domains, find relevant literature, and generate a summary with citations.\n\nSequence:\n${sequence.slice(0, 500)}`,
      agent_config: {
        agents_to_use: [
          "sequence_analysis",
          "structure_prediction",
          "literature_mining",
          "report_generation",
        ],
        auto_approve: true,
        include_report: true,
      },
      context: { sequence },
    });
    router.push(`/analyses/${result.id}`);
  };

  const handleSearch = async () => {
    if (!sequence.trim()) return;
    try {
      const results = await sequenceSearch.mutateAsync({ sequence });
      setSearchResults(results);
    } catch {
      // Error state handled by mutation
    }
  };

  const handleBlast = async () => {
    if (!sequence.trim()) return;
    try {
      const results = await blastSearch.mutateAsync({ sequence });
      setBlastResults(results);
    } catch {
      // Error state handled by mutation
    }
  };

  const handleAnnotate = async () => {
    if (!sequence.trim()) return;
    try {
      const result = await sequenceAnnotation.mutateAsync({ sequence });
      setAnnotation(result);
    } catch {
      // Error state handled by mutation
    }
  };

  const isAnyLoading =
    sequenceSearch.isPending ||
    blastSearch.isPending ||
    sequenceAnnotation.isPending ||
    createWorkflow.isPending;

  return (
    <div className="space-y-4 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
            Sequence Analysis
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            Paste or upload a sequence to search, align, and annotate.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleSearch}
            disabled={!sequence.trim() || isAnyLoading}
            className="flex items-center gap-2 rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-primary-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {sequenceSearch.isPending ? (
              <Spinner className="h-4 w-4" />
            ) : (
              <Search className="h-4 w-4" />
            )}
            Search Similar
          </button>
          <button
            onClick={handleBlast}
            disabled={!sequence.trim() || isAnyLoading}
            className="flex items-center gap-2 rounded-lg bg-accent-500 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-accent-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {blastSearch.isPending ? (
              <Spinner className="h-4 w-4" />
            ) : (
              <Zap className="h-4 w-4" />
            )}
            Run BLAST
          </button>
          <button
            onClick={handleAnnotate}
            disabled={!sequence.trim() || isAnyLoading}
            className="flex items-center gap-2 rounded-lg border border-[var(--dgr-border)] px-4 py-2 text-sm font-medium text-[var(--dgr-text)] transition-colors hover:bg-surface-100 disabled:cursor-not-allowed disabled:opacity-50 dark:hover:bg-surface-800"
          >
            {sequenceAnnotation.isPending ? (
              <Spinner className="h-4 w-4" />
            ) : (
              <FileText className="h-4 w-4" />
            )}
            Annotate
          </button>
          <button
            onClick={handleFullAnalysis}
            disabled={!sequence.trim() || isAnyLoading || createWorkflow.isPending || !projects?.length}
            className="flex items-center gap-2 rounded-lg bg-gradient-to-r from-primary-600 to-accent-500 px-4 py-2 text-sm font-medium text-white shadow-sm transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {createWorkflow.isPending ? (
              <Spinner className="h-4 w-4" />
            ) : (
              <Sparkles className="h-4 w-4" />
            )}
            AI Full Analysis
          </button>
        </div>
      </div>

      {/* Split pane layout */}
      <div className="grid h-[calc(100vh-220px)] grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Left: Sequence input */}
        <div className="flex flex-col overflow-hidden rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]">
          <SequenceInput
            value={sequence}
            onChange={setSequence}
            className="flex-1"
          />
        </div>

        {/* Right: Results */}
        <div className="overflow-hidden rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]">
          <ResultsPanel
            searchResults={searchResults}
            blastResults={blastResults}
            annotation={annotation}
            isSearching={sequenceSearch.isPending}
            isBlasting={blastSearch.isPending}
            isAnnotating={sequenceAnnotation.isPending}
            className="h-full"
          />
        </div>
      </div>
    </div>
  );
}
