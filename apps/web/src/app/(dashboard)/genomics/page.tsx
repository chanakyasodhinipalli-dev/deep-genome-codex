"use client";

import { useState, useCallback } from "react";
import {
  Microscope,
  Loader2,
  AlertCircle,
  Play,
  Dna,
  GitCompareArrows,
  Layers,
  CheckCircle2,
  ArrowRight,
  BarChart3,
  Search,
} from "lucide-react";
import { cn } from "@/lib/utils";
import {
  useEvo2Analyze,
  useEvo2Generate,
  useComparativeJob,
  useCreateComparativeJob,
  useMultiOmicsJob,
  useCreateMultiOmicsJob,
  type Evo2Analysis,
  type OmicsDataType,
  type IntegrationMethod,
} from "@/lib/api/genomics";
import { EmptyState } from "@/components/shared/EmptyState";

type Tab = "evo2" | "comparative" | "multi-omics";

const OMICS_TYPES: { value: OmicsDataType; label: string }[] = [
  { value: "genomics", label: "Genomics" },
  { value: "transcriptomics", label: "Transcriptomics" },
  { value: "proteomics", label: "Proteomics" },
  { value: "metabolomics", label: "Metabolomics" },
  { value: "epigenomics", label: "Epigenomics" },
];

const INTEGRATION_METHODS: { value: IntegrationMethod; label: string; description: string }[] = [
  { value: "correlation", label: "Correlation Analysis", description: "Compute pairwise correlations across omics layers." },
  { value: "factor_analysis", label: "Factor Analysis", description: "Identify latent factors driving multi-omics variation." },
  { value: "network_inference", label: "Network Inference", description: "Infer regulatory networks from multi-omics data." },
  { value: "pathway_enrichment", label: "Pathway Enrichment", description: "Identify enriched biological pathways across omics." },
];

const REFERENCE_GENOMES = [
  "GRCh38 (Human)",
  "GRCm39 (Mouse)",
  "GRCz11 (Zebrafish)",
  "TAIR10 (Arabidopsis)",
  "R64 (Yeast S. cerevisiae)",
  "ASM294v2 (S. pombe)",
  "dm6 (D. melanogaster)",
  "ce11 (C. elegans)",
];

export default function GenomicsPage() {
  const [activeTab, setActiveTab] = useState<Tab>("evo2");

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-[var(--dgr-text)]">Genomics</h1>
        <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
          Advanced genomic analysis with Evo 2, comparative genomics, and
          multi-omics integration.
        </p>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-1 w-fit">
        {(
          [
            { key: "evo2", label: "Evo 2 Analysis", icon: Dna },
            { key: "comparative", label: "Comparative Genomics", icon: GitCompareArrows },
            { key: "multi-omics", label: "Multi-Omics Integration", icon: Layers },
          ] as const
        ).map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            onClick={() => setActiveTab(key)}
            className={cn(
              "flex items-center gap-1.5 rounded-md px-4 py-2 text-sm font-medium transition-colors",
              activeTab === key
                ? "bg-primary-700 text-white"
                : "text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
            )}
          >
            <Icon className="h-4 w-4" />
            {label}
          </button>
        ))}
      </div>

      {activeTab === "evo2" && <Evo2Tab />}
      {activeTab === "comparative" && <ComparativeTab />}
      {activeTab === "multi-omics" && <MultiOmicsTab />}
    </div>
  );
}

function Evo2Tab() {
  const [mode, setMode] = useState<"analyze" | "generate">("analyze");
  const [sequence, setSequence] = useState("");
  const [generateLength, setGenerateLength] = useState(1000);
  const [gcContent, setGcContent] = useState(0.5);
  const [result, setResult] = useState<Evo2Analysis | null>(null);

  const analyze = useEvo2Analyze();
  const generate = useEvo2Generate();

  const handleAnalyze = useCallback(() => {
    if (!sequence.trim()) return;
    analyze.mutate(
      { sequence: sequence.replace(/\s+/g, "") },
      { onSuccess: (data) => setResult(data) }
    );
  }, [sequence, analyze]);

  const handleGenerate = useCallback(() => {
    generate.mutate(
      {
        promptSequence: sequence.trim() || undefined,
        length: generateLength,
        gcContent,
      },
      { onSuccess: (data) => setResult(data) }
    );
  }, [sequence, generateLength, gcContent, generate]);

  return (
    <div className="space-y-5">
      {/* Mode toggle */}
      <div className="flex gap-2">
        <button
          onClick={() => setMode("analyze")}
          className={cn(
            "rounded-lg px-4 py-2 text-sm font-medium transition-colors",
            mode === "analyze"
              ? "bg-accent-600 text-white"
              : "border border-[var(--dgr-border)] text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
          )}
        >
          <Search className="inline h-4 w-4 mr-1.5" />
          Analyze Sequence
        </button>
        <button
          onClick={() => setMode("generate")}
          className={cn(
            "rounded-lg px-4 py-2 text-sm font-medium transition-colors",
            mode === "generate"
              ? "bg-accent-600 text-white"
              : "border border-[var(--dgr-border)] text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
          )}
        >
          <Dna className="inline h-4 w-4 mr-1.5" />
          Generate DNA
        </button>
      </div>

      {/* Input */}
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5 space-y-4">
        <div>
          <label className="mb-1.5 block text-xs font-medium text-[var(--dgr-text)]">
            {mode === "analyze" ? "DNA Sequence" : "Prompt Sequence (optional)"}
          </label>
          <textarea
            value={sequence}
            onChange={(e) => setSequence(e.target.value)}
            placeholder={
              mode === "analyze"
                ? "ATGCGATCGATCGATCGATCG..."
                : "Optional seed sequence for generation..."
            }
            className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 font-mono text-sm text-[var(--dgr-text)] placeholder-surface-400 focus:border-accent-500 focus:outline-none focus:ring-1 focus:ring-accent-500"
            rows={4}
          />
        </div>

        {mode === "generate" && (
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Target Length (bp)
              </label>
              <input
                type="number"
                min={100}
                max={100000}
                value={generateLength}
                onChange={(e) => setGenerateLength(parseInt(e.target.value) || 1000)}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>
            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="text-xs font-medium text-[var(--dgr-text)]">
                  GC Content
                </label>
                <span className="text-xs text-[var(--dgr-text-secondary)]">
                  {(gcContent * 100).toFixed(0)}%
                </span>
              </div>
              <input
                type="range"
                min="0.2"
                max="0.8"
                step="0.01"
                value={gcContent}
                onChange={(e) => setGcContent(parseFloat(e.target.value))}
                className="w-full h-1.5 rounded-full appearance-none bg-surface-200 dark:bg-surface-700 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:h-3.5 [&::-webkit-slider-thumb]:w-3.5 [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-accent-500"
              />
            </div>
          </div>
        )}

        <div className="flex items-center gap-3">
          <button
            onClick={mode === "analyze" ? handleAnalyze : handleGenerate}
            disabled={
              (mode === "analyze" && !sequence.trim()) ||
              analyze.isPending ||
              generate.isPending
            }
            className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
          >
            {analyze.isPending || generate.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Play className="h-4 w-4" />
            )}
            {mode === "analyze" ? "Analyze" : "Generate"}
          </button>
        </div>

        {(analyze.isError || generate.isError) && (
          <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
            <AlertCircle className="h-4 w-4 shrink-0" />
            Operation failed. Please try again.
          </div>
        )}
      </div>

      {/* Results */}
      {result && result.status === "completed" && (
        <div className="space-y-4 animate-fade-in">
          {result.analysisResult && (
            <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
              <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-3">
                Analysis Results
              </h3>
              <p className="text-sm text-[var(--dgr-text-secondary)] mb-4">
                {result.analysisResult.summary}
              </p>

              <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 mb-4">
                <p className="text-xs font-medium text-[var(--dgr-text)] mb-1">
                  Overall Score
                </p>
                <div className="flex items-center gap-3">
                  <div className="flex-1 h-2 rounded-full bg-surface-200 dark:bg-surface-700">
                    <div
                      className="h-2 rounded-full bg-accent-500"
                      style={{
                        width: `${result.analysisResult.overallScore * 100}%`,
                      }}
                    />
                  </div>
                  <span className="text-sm font-semibold text-[var(--dgr-text)]">
                    {(result.analysisResult.overallScore * 100).toFixed(1)}%
                  </span>
                </div>
              </div>

              {result.analysisResult.functionalRegions.length > 0 && (
                <div>
                  <h4 className="text-xs font-semibold text-[var(--dgr-text)] mb-2">
                    Functional Regions
                  </h4>
                  <div className="space-y-1">
                    {result.analysisResult.functionalRegions.map(
                      (region, idx) => (
                        <div
                          key={idx}
                          className="flex items-center justify-between rounded-lg px-3 py-2 text-xs hover:bg-surface-100 dark:hover:bg-surface-800"
                        >
                          <div className="flex items-center gap-2">
                            <span className="rounded bg-primary-100 px-1.5 py-0.5 text-[10px] font-medium text-primary-700 dark:bg-primary-900/30 dark:text-primary-400">
                              {region.type}
                            </span>
                            <span className="text-[var(--dgr-text)]">
                              {region.start}-{region.end}
                            </span>
                          </div>
                          <span className="text-[var(--dgr-text-secondary)]">
                            {(region.confidence * 100).toFixed(0)}% confidence
                          </span>
                        </div>
                      )
                    )}
                  </div>
                </div>
              )}
            </div>
          )}

          {result.generateResult && (
            <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
              <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-3">
                Generated Sequence
              </h3>
              <p className="text-sm text-[var(--dgr-text-secondary)] mb-4">
                {result.generateResult.summary}
              </p>

              <div className="grid grid-cols-3 gap-3 mb-4">
                <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center">
                  <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                    Length
                  </p>
                  <p className="text-sm font-semibold text-[var(--dgr-text)]">
                    {result.generateResult.length.toLocaleString()} bp
                  </p>
                </div>
                <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center">
                  <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                    GC Content
                  </p>
                  <p className="text-sm font-semibold text-[var(--dgr-text)]">
                    {(result.generateResult.gcContent * 100).toFixed(1)}%
                  </p>
                </div>
                <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-center">
                  <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                    Quality
                  </p>
                  <p className="text-sm font-semibold text-[var(--dgr-text)]">
                    {(result.generateResult.qualityScore * 100).toFixed(0)}%
                  </p>
                </div>
              </div>

              <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 max-h-32 overflow-auto">
                <p className="font-mono text-[10px] text-[var(--dgr-text)] break-all leading-relaxed">
                  {result.generateResult.generatedSequence}
                </p>
              </div>

              {result.generateResult.motifs.length > 0 && (
                <div className="mt-3">
                  <h4 className="text-xs font-semibold text-[var(--dgr-text)] mb-2">
                    Detected Motifs
                  </h4>
                  <div className="flex flex-wrap gap-2">
                    {result.generateResult.motifs.map((motif, idx) => (
                      <span
                        key={idx}
                        className="rounded-full bg-primary-100 px-2.5 py-1 text-[10px] font-medium text-primary-700 dark:bg-primary-900/30 dark:text-primary-400"
                      >
                        {motif.name} @ {motif.position}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {result && (result.status === "running" || result.status === "pending") && (
        <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--dgr-border)] py-16 text-center">
          <Loader2 className="h-10 w-10 animate-spin text-accent-500" />
          <p className="mt-4 text-sm font-medium text-[var(--dgr-text)]">
            Processing with Evo 2...
          </p>
        </div>
      )}

      {!result && (
        <EmptyState
          icon={Dna}
          title="Evo 2 Genomics"
          description="Analyze DNA sequences for functional predictions or generate novel sequences with the Evo 2 foundation model."
        />
      )}
    </div>
  );
}

function ComparativeTab() {
  const [referenceGenome, setReferenceGenome] = useState("");
  const [queryGenomes, setQueryGenomes] = useState<string[]>([]);
  const [queryInput, setQueryInput] = useState("");
  const [jobId, setJobId] = useState<string | null>(null);

  const createJob = useCreateComparativeJob();
  const { data: job } = useComparativeJob(jobId ?? "");

  const handleAddQuery = useCallback(() => {
    if (queryInput.trim() && !queryGenomes.includes(queryInput.trim())) {
      setQueryGenomes((prev) => [...prev, queryInput.trim()]);
      setQueryInput("");
    }
  }, [queryInput, queryGenomes]);

  const handleRemoveQuery = useCallback((genome: string) => {
    setQueryGenomes((prev) => prev.filter((g) => g !== genome));
  }, []);

  const handleSubmit = useCallback(() => {
    if (!referenceGenome || queryGenomes.length === 0) return;
    createJob.mutate(
      { referenceGenome, queryGenomes },
      { onSuccess: (data) => setJobId(data.id) }
    );
  }, [referenceGenome, queryGenomes, createJob]);

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5 space-y-4">
        <h3 className="text-sm font-semibold text-[var(--dgr-text)]">
          Comparative Genomics Analysis
        </h3>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--dgr-text)]">
              Reference Genome
            </label>
            <select
              value={referenceGenome}
              onChange={(e) => setReferenceGenome(e.target.value)}
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            >
              <option value="">Select reference...</option>
              {REFERENCE_GENOMES.map((g) => (
                <option key={g} value={g}>
                  {g}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--dgr-text)]">
              Add Query Genome
            </label>
            <div className="flex gap-2">
              <select
                value={queryInput}
                onChange={(e) => setQueryInput(e.target.value)}
                className="flex-1 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              >
                <option value="">Select query...</option>
                {REFERENCE_GENOMES.filter(
                  (g) => g !== referenceGenome && !queryGenomes.includes(g)
                ).map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </select>
              <button
                onClick={handleAddQuery}
                disabled={!queryInput}
                className="rounded-lg bg-primary-700 px-3 py-2 text-sm text-white hover:bg-primary-600 disabled:opacity-50"
              >
                Add
              </button>
            </div>
          </div>
        </div>

        {queryGenomes.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {queryGenomes.map((genome) => (
              <span
                key={genome}
                className="flex items-center gap-1.5 rounded-full bg-primary-100 px-3 py-1 text-xs font-medium text-primary-700 dark:bg-primary-900/30 dark:text-primary-400"
              >
                {genome}
                <button
                  onClick={() => handleRemoveQuery(genome)}
                  className="rounded-full hover:bg-primary-200 dark:hover:bg-primary-800 p-0.5"
                >
                  <span className="sr-only">Remove</span>
                  <span className="text-[10px]">&times;</span>
                </button>
              </span>
            ))}
          </div>
        )}

        <button
          onClick={handleSubmit}
          disabled={
            !referenceGenome ||
            queryGenomes.length === 0 ||
            createJob.isPending
          }
          className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
        >
          {createJob.isPending ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <GitCompareArrows className="h-4 w-4" />
          )}
          Run Comparison
        </button>

        {createJob.isError && (
          <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
            <AlertCircle className="h-4 w-4 shrink-0" />
            Failed to create comparative analysis. Please try again.
          </div>
        )}
      </div>

      {/* Results */}
      {job && job.status === "completed" && (
        <div className="space-y-4 animate-fade-in">
          {job.summary && (
            <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
              <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-2">
                Summary
              </h3>
              <p className="text-sm text-[var(--dgr-text-secondary)]">
                {job.summary}
              </p>
            </div>
          )}

          {/* Alignments */}
          {job.alignments.length > 0 && (
            <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
              <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-3">
                Alignments ({job.alignments.length})
              </h3>
              <div className="space-y-2 max-h-[400px] overflow-y-auto scrollbar-thin">
                {job.alignments.map((aln, idx) => (
                  <div
                    key={idx}
                    className="flex items-center gap-3 rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 text-xs"
                  >
                    <div className="flex-1">
                      <span className="font-medium text-[var(--dgr-text)]">
                        {aln.referenceRegion.chromosome}:
                        {aln.referenceRegion.start.toLocaleString()}-
                        {aln.referenceRegion.end.toLocaleString()}
                      </span>
                    </div>
                    <ArrowRight className="h-3.5 w-3.5 text-[var(--dgr-text-secondary)]" />
                    <div className="flex-1">
                      <span className="font-medium text-[var(--dgr-text)]">
                        {aln.queryRegion.chromosome}:
                        {aln.queryRegion.start.toLocaleString()}-
                        {aln.queryRegion.end.toLocaleString()}
                      </span>
                    </div>
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-[10px] font-medium",
                        aln.type === "syntenic" &&
                          "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
                        aln.type === "inversion" &&
                          "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
                        aln.type === "translocation" &&
                          "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
                        aln.type === "duplication" &&
                          "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400"
                      )}
                    >
                      {aln.type}
                    </span>
                    <span className="text-[var(--dgr-text-secondary)]">
                      {(aln.identity * 100).toFixed(1)}% identity
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Conserved regions */}
          {job.conservedRegions.length > 0 && (
            <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
              <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-3">
                Conserved Regions ({job.conservedRegions.length})
              </h3>
              <div className="space-y-1">
                {job.conservedRegions.map((region, idx) => (
                  <div
                    key={idx}
                    className="flex items-center justify-between rounded-lg px-3 py-2 text-xs hover:bg-surface-100 dark:hover:bg-surface-800"
                  >
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-[var(--dgr-text)]">
                        {region.chromosome}:{region.start.toLocaleString()}-
                        {region.end.toLocaleString()}
                      </span>
                      {region.annotation && (
                        <span className="rounded bg-surface-100 px-1.5 py-0.5 text-[10px] text-[var(--dgr-text-secondary)] dark:bg-surface-800">
                          {region.annotation}
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="w-16 h-1.5 rounded-full bg-surface-200 dark:bg-surface-700">
                        <div
                          className="h-1.5 rounded-full bg-green-500"
                          style={{
                            width: `${region.conservationScore * 100}%`,
                          }}
                        />
                      </div>
                      <span className="text-[var(--dgr-text-secondary)] w-12 text-right">
                        {(region.conservationScore * 100).toFixed(0)}%
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Phylogenetic tree */}
          {job.phylogeneticTree && (
            <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
              <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-3">
                Phylogenetic Tree
              </h3>
              <PhyloTreeNode
                node={job.phylogeneticTree}
                depth={0}
              />
            </div>
          )}
        </div>
      )}

      {job && (job.status === "running" || job.status === "pending") && (
        <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--dgr-border)] py-16 text-center">
          <Loader2 className="h-10 w-10 animate-spin text-accent-500" />
          <p className="mt-4 text-sm font-medium text-[var(--dgr-text)]">
            Running comparative analysis...
          </p>
        </div>
      )}

      {job && job.status === "failed" && (
        <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-5 dark:border-red-800 dark:bg-red-900/20">
          <AlertCircle className="h-5 w-5 shrink-0 text-red-500 mt-0.5" />
          <div>
            <p className="text-sm font-medium text-red-700 dark:text-red-400">
              Analysis failed
            </p>
            <p className="mt-1 text-xs text-red-600 dark:text-red-300">
              {job.errorMessage ?? "An unexpected error occurred."}
            </p>
          </div>
        </div>
      )}

      {!job && (
        <EmptyState
          icon={GitCompareArrows}
          title="Comparative Genomics"
          description="Select a reference and query genomes to compare synteny, conservation, and phylogenetic relationships."
        />
      )}
    </div>
  );
}

function PhyloTreeNode({
  node,
  depth,
}: {
  node: { name: string; branchLength: number; children: typeof node[]; bootstrapSupport: number | null };
  depth: number;
}) {
  return (
    <div className="ml-4" style={{ marginLeft: depth > 0 ? `${depth * 16}px` : 0 }}>
      <div className="flex items-center gap-2 py-1">
        {node.children.length > 0 && (
          <div className="w-4 h-px bg-[var(--dgr-border)]" />
        )}
        <span className="text-xs font-medium text-[var(--dgr-text)]">
          {node.name || "Internal node"}
        </span>
        <span className="text-[10px] text-[var(--dgr-text-secondary)]">
          ({node.branchLength.toFixed(4)})
        </span>
        {node.bootstrapSupport !== null && (
          <span className="rounded bg-surface-100 px-1.5 py-0.5 text-[10px] text-[var(--dgr-text-secondary)] dark:bg-surface-800">
            BS: {node.bootstrapSupport}
          </span>
        )}
      </div>
      {node.children.map((child, idx) => (
        <PhyloTreeNode key={idx} node={child} depth={depth + 1} />
      ))}
    </div>
  );
}

function MultiOmicsTab() {
  const [selectedDataTypes, setSelectedDataTypes] = useState<OmicsDataType[]>([]);
  const [datasetIds, setDatasetIds] = useState("");
  const [integrationMethod, setIntegrationMethod] = useState<IntegrationMethod>("correlation");
  const [jobId, setJobId] = useState<string | null>(null);

  const createJob = useCreateMultiOmicsJob();
  const { data: job } = useMultiOmicsJob(jobId ?? "");

  const toggleDataType = useCallback((type: OmicsDataType) => {
    setSelectedDataTypes((prev) =>
      prev.includes(type)
        ? prev.filter((t) => t !== type)
        : [...prev, type]
    );
  }, []);

  const handleSubmit = useCallback(() => {
    const ids = datasetIds
      .split(/[,\n]/)
      .map((s) => s.trim())
      .filter((s) => s.length > 0);
    if (selectedDataTypes.length < 2 || ids.length === 0) return;
    createJob.mutate(
      { dataTypes: selectedDataTypes, datasetIds: ids, integrationMethod },
      { onSuccess: (data) => setJobId(data.id) }
    );
  }, [selectedDataTypes, datasetIds, integrationMethod, createJob]);

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5 space-y-4">
        <h3 className="text-sm font-semibold text-[var(--dgr-text)]">
          Multi-Omics Integration
        </h3>

        {/* Data types */}
        <div>
          <label className="mb-2 block text-xs font-medium text-[var(--dgr-text)]">
            Select Data Types (at least 2)
          </label>
          <div className="flex flex-wrap gap-2">
            {OMICS_TYPES.map(({ value, label }) => (
              <button
                key={value}
                onClick={() => toggleDataType(value)}
                className={cn(
                  "rounded-lg border px-3 py-2 text-xs font-medium transition-colors",
                  selectedDataTypes.includes(value)
                    ? "border-accent-500 bg-accent-50 text-accent-700 dark:bg-accent-900/20 dark:text-accent-400 dark:border-accent-700"
                    : "border-[var(--dgr-border)] text-[var(--dgr-text-secondary)] hover:border-surface-300"
                )}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {/* Dataset IDs */}
        <div>
          <label className="mb-1.5 block text-xs font-medium text-[var(--dgr-text)]">
            Dataset IDs
          </label>
          <textarea
            value={datasetIds}
            onChange={(e) => setDatasetIds(e.target.value)}
            placeholder="Enter dataset IDs, one per line or comma-separated"
            className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 font-mono text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            rows={3}
          />
        </div>

        {/* Integration method */}
        <div>
          <label className="mb-2 block text-xs font-medium text-[var(--dgr-text)]">
            Integration Method
          </label>
          <div className="grid gap-3 sm:grid-cols-2">
            {INTEGRATION_METHODS.map(({ value, label, description }) => (
              <button
                key={value}
                onClick={() => setIntegrationMethod(value)}
                className={cn(
                  "rounded-lg border p-3 text-left transition-colors",
                  integrationMethod === value
                    ? "border-accent-500 bg-accent-50/50 ring-1 ring-accent-500 dark:bg-accent-900/10"
                    : "border-[var(--dgr-border)] hover:border-surface-300 dark:hover:border-surface-600"
                )}
              >
                <span className="text-xs font-semibold text-[var(--dgr-text)]">
                  {label}
                </span>
                <p className="mt-0.5 text-[10px] text-[var(--dgr-text-secondary)]">
                  {description}
                </p>
              </button>
            ))}
          </div>
        </div>

        <button
          onClick={handleSubmit}
          disabled={
            selectedDataTypes.length < 2 ||
            !datasetIds.trim() ||
            createJob.isPending
          }
          className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
        >
          {createJob.isPending ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <Layers className="h-4 w-4" />
          )}
          Run Integration
        </button>

        {createJob.isError && (
          <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
            <AlertCircle className="h-4 w-4 shrink-0" />
            Failed to create multi-omics job. Please try again.
          </div>
        )}
      </div>

      {/* Results */}
      {job && job.status === "completed" && (
        <div className="space-y-4 animate-fade-in">
          {job.summary && (
            <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
              <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-2">
                Summary
              </h3>
              <p className="text-sm text-[var(--dgr-text-secondary)]">
                {job.summary}
              </p>
            </div>
          )}

          {/* Key findings */}
          {job.keyFindings.length > 0 && (
            <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
              <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-3">
                Key Findings ({job.keyFindings.length})
              </h3>
              <div className="space-y-3">
                {job.keyFindings.map((finding, idx) => (
                  <div
                    key={idx}
                    className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-4"
                  >
                    <div className="flex items-center justify-between mb-1">
                      <h4 className="text-xs font-semibold text-[var(--dgr-text)]">
                        {finding.title}
                      </h4>
                      <span className="text-[10px] text-[var(--dgr-text-secondary)]">
                        {(finding.confidence * 100).toFixed(0)}% confidence
                      </span>
                    </div>
                    <p className="text-[10px] text-[var(--dgr-text-secondary)] mb-2">
                      {finding.description}
                    </p>
                    <div className="flex flex-wrap gap-1">
                      {finding.relatedFeatures.map((feature, fIdx) => (
                        <span
                          key={fIdx}
                          className="rounded bg-surface-100 px-1.5 py-0.5 text-[10px] text-[var(--dgr-text-secondary)] dark:bg-surface-800"
                        >
                          {feature}
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Correlations heatmap-like display */}
          {job.correlations.length > 0 && (
            <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
              <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-3">
                <BarChart3 className="inline h-4 w-4 mr-1.5" />
                Correlations ({job.correlations.length})
              </h3>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[var(--dgr-border)]">
                      <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                        Feature 1
                      </th>
                      <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                        Feature 2
                      </th>
                      <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                        Correlation
                      </th>
                      <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                        p-value
                      </th>
                      <th className="pb-2 text-center font-medium text-[var(--dgr-text-secondary)]">
                        Significance
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {job.correlations.slice(0, 50).map((corr, idx) => (
                      <tr
                        key={idx}
                        className="border-b border-[var(--dgr-border)] last:border-0"
                      >
                        <td className="py-2 pr-3">
                          <div>
                            <span className="font-medium text-[var(--dgr-text)]">
                              {corr.feature1}
                            </span>
                            <span className="ml-1 text-[10px] text-[var(--dgr-text-secondary)]">
                              ({corr.feature1Type})
                            </span>
                          </div>
                        </td>
                        <td className="py-2 pr-3">
                          <div>
                            <span className="font-medium text-[var(--dgr-text)]">
                              {corr.feature2}
                            </span>
                            <span className="ml-1 text-[10px] text-[var(--dgr-text-secondary)]">
                              ({corr.feature2Type})
                            </span>
                          </div>
                        </td>
                        <td className="py-2 pr-3 text-right">
                          <span
                            className={cn(
                              "font-mono font-medium",
                              corr.correlation > 0
                                ? "text-green-600 dark:text-green-400"
                                : "text-red-600 dark:text-red-400"
                            )}
                          >
                            {corr.correlation > 0 ? "+" : ""}
                            {corr.correlation.toFixed(3)}
                          </span>
                        </td>
                        <td className="py-2 pr-3 text-right font-mono text-[var(--dgr-text-secondary)]">
                          {corr.pValue < 0.001
                            ? corr.pValue.toExponential(2)
                            : corr.pValue.toFixed(4)}
                        </td>
                        <td className="py-2 text-center">
                          <span
                            className={cn(
                              "rounded-full px-2 py-0.5 text-[10px] font-medium",
                              corr.significance === "high" &&
                                "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
                              corr.significance === "medium" &&
                                "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
                              corr.significance === "low" &&
                                "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400"
                            )}
                          >
                            {corr.significance}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Enriched pathways */}
          {job.enrichedPathways.length > 0 && (
            <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
              <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-3">
                Enriched Pathways ({job.enrichedPathways.length})
              </h3>
              <div className="space-y-1">
                {job.enrichedPathways.map((pathway, idx) => (
                  <div
                    key={idx}
                    className="flex items-center justify-between rounded-lg px-3 py-2 text-xs hover:bg-surface-100 dark:hover:bg-surface-800"
                  >
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-primary-100 px-1.5 py-0.5 text-[10px] font-mono text-primary-700 dark:bg-primary-900/30 dark:text-primary-400">
                        {pathway.pathwayId}
                      </span>
                      <span className="font-medium text-[var(--dgr-text)]">
                        {pathway.name}
                      </span>
                    </div>
                    <div className="flex items-center gap-3 text-[10px] text-[var(--dgr-text-secondary)]">
                      <span>ES: {pathway.enrichmentScore.toFixed(2)}</span>
                      <span>p: {pathway.pValue.toExponential(2)}</span>
                      <div className="flex gap-1">
                        {pathway.involvedOmicsTypes.map((type) => (
                          <span
                            key={type}
                            className="rounded bg-surface-100 px-1 py-0.5 text-[9px] dark:bg-surface-800"
                          >
                            {type.slice(0, 4)}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {job && (job.status === "running" || job.status === "pending") && (
        <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--dgr-border)] py-16 text-center">
          <Loader2 className="h-10 w-10 animate-spin text-accent-500" />
          <p className="mt-4 text-sm font-medium text-[var(--dgr-text)]">
            Integrating multi-omics data...
          </p>
        </div>
      )}

      {job && job.status === "failed" && (
        <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-5 dark:border-red-800 dark:bg-red-900/20">
          <AlertCircle className="h-5 w-5 shrink-0 text-red-500 mt-0.5" />
          <div>
            <p className="text-sm font-medium text-red-700 dark:text-red-400">
              Integration failed
            </p>
            <p className="mt-1 text-xs text-red-600 dark:text-red-300">
              {job.errorMessage ?? "An unexpected error occurred."}
            </p>
          </div>
        </div>
      )}

      {!job && (
        <EmptyState
          icon={Layers}
          title="Multi-Omics Integration"
          description="Select at least two omics data types and datasets to perform integrative analysis."
        />
      )}
    </div>
  );
}
