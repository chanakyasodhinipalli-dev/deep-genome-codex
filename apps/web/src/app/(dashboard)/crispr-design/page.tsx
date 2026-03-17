"use client";

import { useState, useCallback } from "react";
import {
  Scissors,
  Loader2,
  AlertCircle,
  CheckCircle2,
  Search,
  ArrowLeft,
  Target,
  AlertTriangle,
  Copy,
  Dna,
  Table2,
  Star,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useQuery, useMutation } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";

type CRISPRSystem = "cas9" | "cas12a" | "base_editor_abe" | "base_editor_cbe" | "prime_editor";
type ApplicationType = "knockout" | "knockin" | "activation" | "repression" | "screening";

interface GeneSearchResult {
  geneId: string;
  symbol: string;
  name: string;
  species: string;
  chromosome: string;
  startPos: number;
  endPos: number;
  strand: string;
  exonCount: number;
}

interface GuideRNA {
  id: string;
  sequence: string;
  pamSequence: string;
  pamPosition: "3prime" | "5prime";
  strand: string;
  chromosome: string;
  startPos: number;
  endPos: number;
  exonNumber: number | null;
  onTargetScore: number;
  offTargetScore: number;
  specificityScore: number;
  gcContent: number;
  selfComplementarity: number;
  offTargets: OffTarget[];
  selected: boolean;
}

interface OffTarget {
  chromosome: string;
  position: number;
  strand: string;
  sequence: string;
  mismatches: number;
  mismatchPositions: number[];
  gene: string | null;
  inExon: boolean;
  cfdScore: number;
}

interface RepairTemplate {
  id: string;
  guideId: string;
  type: "ssODN" | "dsDNA" | "plasmid";
  sequence: string;
  leftHomologyArm: string;
  rightHomologyArm: string;
  insertSequence: string;
  totalLength: number;
}

interface OligoSequence {
  id: string;
  guideId: string;
  name: string;
  type: "forward_oligo" | "reverse_oligo" | "scaffold" | "primer_fwd" | "primer_rev";
  sequence: string;
  length: number;
  tm: number | null;
  gcPercent: number;
  purpose: string;
}

interface ValidationPrimer {
  guideId: string;
  forwardPrimer: string;
  reversePrimer: string;
  productSize: number;
  forwardTm: number;
  reverseTm: number;
  forwardGc: number;
  reverseGc: number;
}

interface DesignResults {
  geneId: string;
  geneSymbol: string;
  crisprSystem: CRISPRSystem;
  applicationType: ApplicationType;
  guides: GuideRNA[];
  repairTemplates: RepairTemplate[];
  oligos: OligoSequence[];
  validationPrimers: ValidationPrimer[];
}

function useGeneSearch(query: string) {
  return useQuery({
    queryKey: ["gene-search", query],
    queryFn: () =>
      apiClient.get<GeneSearchResult[]>(
        `/api/v1/crispr/genes/search?q=${encodeURIComponent(query)}`
      ),
    enabled: query.length >= 2,
  });
}

function useDesignGuides() {
  return useMutation({
    mutationFn: (data: {
      geneId: string;
      crisprSystem: CRISPRSystem;
      applicationType: ApplicationType;
      targetExons?: number[];
      insertSequence?: string;
    }) =>
      apiClient.post<DesignResults>("/api/v1/crispr/design", data),
  });
}

const SYSTEM_DESCRIPTIONS: Record<CRISPRSystem, { label: string; description: string }> = {
  cas9: { label: "SpCas9", description: "Standard knockout/knockin, NGG PAM" },
  cas12a: { label: "Cas12a (Cpf1)", description: "Alternative nuclease, TTTV PAM, staggered cut" },
  base_editor_abe: { label: "ABE (Adenine Base Editor)", description: "A-to-G conversion without DSBs" },
  base_editor_cbe: { label: "CBE (Cytosine Base Editor)", description: "C-to-T conversion without DSBs" },
  prime_editor: { label: "Prime Editor", description: "Precise edits via reverse transcription" },
};

const APP_DESCRIPTIONS: Record<ApplicationType, { label: string; icon: string }> = {
  knockout: { label: "Knockout", icon: "KO" },
  knockin: { label: "Knock-in", icon: "KI" },
  activation: { label: "CRISPRa", icon: "ON" },
  repression: { label: "CRISPRi", icon: "OFF" },
  screening: { label: "Screening Library", icon: "LIB" },
};

type ViewMode = "search" | "results";

export default function CRISPRDesignPage() {
  const [view, setView] = useState<ViewMode>("search");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedGene, setSelectedGene] = useState<GeneSearchResult | null>(null);
  const [crisprSystem, setCrisprSystem] = useState<CRISPRSystem>("cas9");
  const [appType, setAppType] = useState<ApplicationType>("knockout");
  const [insertSequence, setInsertSequence] = useState("");

  const { data: searchResults } = useGeneSearch(searchQuery);
  const designGuides = useDesignGuides();

  const handleDesign = useCallback(() => {
    if (!selectedGene) return;
    designGuides.mutate(
      {
        geneId: selectedGene.geneId,
        crisprSystem,
        applicationType: appType,
        insertSequence: appType === "knockin" ? insertSequence : undefined,
      },
      { onSuccess: () => setView("results") }
    );
  }, [selectedGene, crisprSystem, appType, insertSequence, designGuides]);

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        {view === "results" && (
          <button
            onClick={() => setView("search")}
            className="flex items-center gap-1 text-xs text-accent-500 hover:text-accent-400 mb-2"
          >
            <ArrowLeft className="h-3 w-3" />
            Back to Design
          </button>
        )}
        <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
          CRISPR Guide Design
        </h1>
        <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
          Design optimized guide RNAs for gene editing with comprehensive
          off-target analysis.
        </p>
      </div>

      {view === "search" && (
        <div className="space-y-6">
          {/* Gene Search */}
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
            <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
              <Search className="inline h-4 w-4 mr-1.5" />
              Gene Search
            </h3>
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[var(--dgr-text-secondary)]" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setSelectedGene(null);
                }}
                placeholder="Search by gene symbol or name (e.g., TP53, BRCA1, EGFR)..."
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] pl-10 pr-3 py-2.5 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
            </div>

            {searchResults && searchResults.length > 0 && !selectedGene && (
              <div className="mt-2 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] max-h-48 overflow-y-auto">
                {searchResults.map((gene) => (
                  <button
                    key={gene.geneId}
                    onClick={() => {
                      setSelectedGene(gene);
                      setSearchQuery(gene.symbol);
                    }}
                    className="w-full flex items-center justify-between px-3 py-2 text-left hover:bg-surface-100 dark:hover:bg-surface-800 border-b border-[var(--dgr-border)] last:border-0"
                  >
                    <div>
                      <span className="text-xs font-semibold text-[var(--dgr-text)]">
                        {gene.symbol}
                      </span>
                      <span className="ml-2 text-[10px] text-[var(--dgr-text-secondary)]">
                        {gene.name}
                      </span>
                    </div>
                    <span className="text-[10px] text-[var(--dgr-text-secondary)]">
                      chr{gene.chromosome}:{gene.startPos.toLocaleString()}-{gene.endPos.toLocaleString()} ({gene.strand}) | {gene.exonCount} exons
                    </span>
                  </button>
                ))}
              </div>
            )}

            {selectedGene && (
              <div className="mt-3 rounded-lg bg-accent-50 border border-accent-200 p-3 dark:bg-accent-900/10 dark:border-accent-800 animate-fade-in">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-accent-500" />
                  <span className="text-xs font-semibold text-[var(--dgr-text)]">
                    {selectedGene.symbol}
                  </span>
                  <span className="text-[10px] text-[var(--dgr-text-secondary)]">
                    {selectedGene.name}
                  </span>
                </div>
                <p className="mt-1 text-[10px] text-[var(--dgr-text-secondary)]">
                  {selectedGene.species} | chr{selectedGene.chromosome}:{selectedGene.startPos.toLocaleString()}-{selectedGene.endPos.toLocaleString()} | {selectedGene.exonCount} exons
                </p>
              </div>
            )}
          </div>

          {/* CRISPR System Selection */}
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
            <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
              <Scissors className="inline h-4 w-4 mr-1.5" />
              CRISPR System
            </h3>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {(Object.entries(SYSTEM_DESCRIPTIONS) as [CRISPRSystem, typeof SYSTEM_DESCRIPTIONS.cas9][]).map(
                ([key, sys]) => (
                  <button
                    key={key}
                    onClick={() => setCrisprSystem(key)}
                    className={cn(
                      "rounded-lg border p-3 text-left transition-colors",
                      key === crisprSystem
                        ? "border-accent-500 bg-accent-50 dark:bg-accent-900/10"
                        : "border-[var(--dgr-border)] bg-[var(--dgr-bg)] hover:border-accent-500/50"
                    )}
                  >
                    <p className="text-xs font-semibold text-[var(--dgr-text)]">
                      {sys.label}
                    </p>
                    <p className="text-[10px] text-[var(--dgr-text-secondary)] mt-0.5">
                      {sys.description}
                    </p>
                  </button>
                )
              )}
            </div>
          </div>

          {/* Application Type */}
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
            <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
              <Target className="inline h-4 w-4 mr-1.5" />
              Application Type
            </h3>
            <div className="flex flex-wrap gap-3">
              {(Object.entries(APP_DESCRIPTIONS) as [ApplicationType, typeof APP_DESCRIPTIONS.knockout][]).map(
                ([key, app]) => (
                  <button
                    key={key}
                    onClick={() => setAppType(key)}
                    className={cn(
                      "flex items-center gap-2 rounded-lg border px-4 py-2.5 transition-colors",
                      key === appType
                        ? "border-accent-500 bg-accent-50 dark:bg-accent-900/10"
                        : "border-[var(--dgr-border)] bg-[var(--dgr-bg)] hover:border-accent-500/50"
                    )}
                  >
                    <span
                      className={cn(
                        "flex h-6 w-6 items-center justify-center rounded text-[9px] font-bold",
                        key === appType
                          ? "bg-accent-600 text-white"
                          : "bg-surface-200 text-surface-600 dark:bg-surface-700 dark:text-surface-400"
                      )}
                    >
                      {app.icon}
                    </span>
                    <span className="text-xs font-medium text-[var(--dgr-text)]">
                      {app.label}
                    </span>
                  </button>
                )
              )}
            </div>

            {appType === "knockin" && (
              <div className="mt-4 animate-fade-in">
                <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                  Insert Sequence
                </label>
                <textarea
                  value={insertSequence}
                  onChange={(e) => setInsertSequence(e.target.value.toUpperCase())}
                  rows={3}
                  placeholder="Enter the DNA sequence to insert..."
                  className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm font-mono text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                />
              </div>
            )}
          </div>

          {/* Design button */}
          <button
            onClick={handleDesign}
            disabled={!selectedGene || designGuides.isPending}
            className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-6 py-2.5 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
          >
            {designGuides.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Scissors className="h-4 w-4" />
            )}
            Design Guides
          </button>

          {designGuides.isError && (
            <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
              <AlertCircle className="h-4 w-4 shrink-0" />
              Failed to design guides. Please check your inputs and try again.
            </div>
          )}
        </div>
      )}

      {view === "results" && designGuides.data && (
        <DesignResultsView results={designGuides.data} />
      )}
    </div>
  );
}

function DesignResultsView({ results }: { results: DesignResults }) {
  const [selectedGuideId, setSelectedGuideId] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const copyToClipboard = useCallback((text: string, id: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  }, []);

  const selectedGuide = results.guides.find((g) => g.id === selectedGuideId);

  return (
    <div className="space-y-4">
      {/* Summary */}
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)]">
            Design Results: {results.geneSymbol}
          </h3>
          <div className="flex gap-2">
            <span className="rounded bg-surface-100 px-2 py-0.5 text-[10px] text-[var(--dgr-text)] dark:bg-surface-800">
              {SYSTEM_DESCRIPTIONS[results.crisprSystem].label}
            </span>
            <span className="rounded bg-surface-100 px-2 py-0.5 text-[10px] text-[var(--dgr-text)] dark:bg-surface-800">
              {APP_DESCRIPTIONS[results.applicationType].label}
            </span>
          </div>
        </div>
        <p className="text-xs text-[var(--dgr-text-secondary)]">
          {results.guides.length} guides designed |{" "}
          {results.guides.filter((g) => g.onTargetScore >= 0.7).length} high-scoring
        </p>
      </div>

      {/* Ranked Guide Table */}
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
        <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
          <Star className="inline h-4 w-4 mr-1.5" />
          Ranked Guide RNAs
        </h3>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-[var(--dgr-border)]">
                <th className="pb-2 pr-2 text-center font-medium text-[var(--dgr-text-secondary)]">#</th>
                <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Sequence</th>
                <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">PAM</th>
                <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">On-Target</th>
                <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">Off-Target</th>
                <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">Specificity</th>
                <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">GC%</th>
                <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Position</th>
                <th className="pb-2 text-center font-medium text-[var(--dgr-text-secondary)]">Off-targets</th>
              </tr>
            </thead>
            <tbody>
              {results.guides.map((guide, idx) => (
                <tr
                  key={guide.id}
                  onClick={() => setSelectedGuideId(guide.id === selectedGuideId ? null : guide.id)}
                  className={cn(
                    "border-b border-[var(--dgr-border)] last:border-0 cursor-pointer transition-colors",
                    guide.id === selectedGuideId
                      ? "bg-accent-50 dark:bg-accent-900/10"
                      : "hover:bg-surface-100 dark:hover:bg-surface-800"
                  )}
                >
                  <td className="py-2 pr-2 text-center font-medium text-[var(--dgr-text)]">
                    {idx + 1}
                  </td>
                  <td className="py-2 pr-3">
                    <div className="flex items-center gap-1">
                      <code className="font-mono text-[10px] text-[var(--dgr-text)]">
                        {guide.sequence}
                      </code>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          copyToClipboard(guide.sequence, guide.id);
                        }}
                        className="shrink-0"
                      >
                        {copiedId === guide.id ? (
                          <CheckCircle2 className="h-3 w-3 text-green-500" />
                        ) : (
                          <Copy className="h-3 w-3 text-[var(--dgr-text-secondary)] hover:text-accent-500" />
                        )}
                      </button>
                    </div>
                  </td>
                  <td className="py-2 pr-3 font-mono text-[10px] text-[var(--dgr-text-secondary)]">
                    {guide.pamSequence}
                  </td>
                  <td className="py-2 pr-3 text-right">
                    <span
                      className={cn(
                        "font-medium",
                        guide.onTargetScore >= 0.7
                          ? "text-green-600"
                          : guide.onTargetScore >= 0.4
                            ? "text-yellow-600"
                            : "text-red-600"
                      )}
                    >
                      {(guide.onTargetScore * 100).toFixed(0)}
                    </span>
                  </td>
                  <td className="py-2 pr-3 text-right">
                    <span
                      className={cn(
                        "font-medium",
                        guide.offTargetScore >= 0.7
                          ? "text-green-600"
                          : guide.offTargetScore >= 0.4
                            ? "text-yellow-600"
                            : "text-red-600"
                      )}
                    >
                      {(guide.offTargetScore * 100).toFixed(0)}
                    </span>
                  </td>
                  <td className="py-2 pr-3 text-right">
                    <span
                      className={cn(
                        "font-medium",
                        guide.specificityScore >= 0.7
                          ? "text-green-600"
                          : guide.specificityScore >= 0.4
                            ? "text-yellow-600"
                            : "text-red-600"
                      )}
                    >
                      {(guide.specificityScore * 100).toFixed(0)}
                    </span>
                  </td>
                  <td className="py-2 pr-3 text-right text-[var(--dgr-text)]">
                    {(guide.gcContent * 100).toFixed(0)}%
                  </td>
                  <td className="py-2 pr-3 text-[10px] text-[var(--dgr-text-secondary)]">
                    chr{guide.chromosome}:{guide.startPos.toLocaleString()}
                    {guide.exonNumber !== null && ` (exon ${guide.exonNumber})`}
                  </td>
                  <td className="py-2 text-center">
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-[10px] font-medium",
                        guide.offTargets.length === 0
                          ? "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400"
                          : guide.offTargets.length <= 3
                            ? "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400"
                            : "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400"
                      )}
                    >
                      {guide.offTargets.length}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Selected Guide Detail */}
      {selectedGuide && (
        <div className="rounded-xl border border-accent-500/30 bg-[var(--dgr-bg-secondary)] p-5 animate-fade-in">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            Guide Detail
          </h3>
          <div className="grid gap-3 sm:grid-cols-2 mb-4">
            <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
              <p className="text-[10px] text-[var(--dgr-text-secondary)]">Full Target</p>
              <code className="text-xs font-mono text-[var(--dgr-text)]">
                {selectedGuide.pamPosition === "3prime"
                  ? `${selectedGuide.sequence}[${selectedGuide.pamSequence}]`
                  : `[${selectedGuide.pamSequence}]${selectedGuide.sequence}`}
              </code>
            </div>
            <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3">
              <p className="text-[10px] text-[var(--dgr-text-secondary)]">Self-Complementarity</p>
              <p className="text-xs font-medium text-[var(--dgr-text)]">
                {selectedGuide.selfComplementarity.toFixed(2)}
              </p>
            </div>
          </div>

          {/* Off-target Analysis */}
          {selectedGuide.offTargets.length > 0 && (
            <div className="mb-4">
              <h4 className="text-xs font-medium text-[var(--dgr-text)] mb-2">
                <AlertTriangle className="inline h-3.5 w-3.5 mr-1 text-yellow-500" />
                Off-target Sites ({selectedGuide.offTargets.length})
              </h4>
              <div className="overflow-x-auto">
                <table className="w-full text-[10px]">
                  <thead>
                    <tr className="border-b border-[var(--dgr-border)]">
                      <th className="pb-1 pr-2 text-left font-medium text-[var(--dgr-text-secondary)]">Location</th>
                      <th className="pb-1 pr-2 text-left font-medium text-[var(--dgr-text-secondary)]">Sequence</th>
                      <th className="pb-1 pr-2 text-right font-medium text-[var(--dgr-text-secondary)]">MM</th>
                      <th className="pb-1 pr-2 text-left font-medium text-[var(--dgr-text-secondary)]">Gene</th>
                      <th className="pb-1 pr-2 text-center font-medium text-[var(--dgr-text-secondary)]">Exonic</th>
                      <th className="pb-1 text-right font-medium text-[var(--dgr-text-secondary)]">CFD</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selectedGuide.offTargets.map((ot, i) => (
                      <tr key={i} className="border-b border-[var(--dgr-border)] last:border-0">
                        <td className="py-1 pr-2 text-[var(--dgr-text-secondary)]">
                          chr{ot.chromosome}:{ot.position.toLocaleString()} ({ot.strand})
                        </td>
                        <td className="py-1 pr-2 font-mono text-[var(--dgr-text)]">
                          {ot.sequence}
                        </td>
                        <td className="py-1 pr-2 text-right text-[var(--dgr-text)]">
                          {ot.mismatches}
                        </td>
                        <td className="py-1 pr-2 text-[var(--dgr-text)]">
                          {ot.gene || "-"}
                        </td>
                        <td className="py-1 pr-2 text-center">
                          {ot.inExon ? (
                            <AlertTriangle className="inline h-3 w-3 text-red-500" />
                          ) : (
                            <span className="text-[var(--dgr-text-secondary)]">-</span>
                          )}
                        </td>
                        <td className="py-1 text-right text-[var(--dgr-text)]">
                          {ot.cfdScore.toFixed(3)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* Repair Templates for this guide */}
          {results.repairTemplates
            .filter((rt) => rt.guideId === selectedGuide.id)
            .map((rt) => (
              <div key={rt.id} className="mb-4">
                <h4 className="text-xs font-medium text-[var(--dgr-text)] mb-2">
                  <Dna className="inline h-3.5 w-3.5 mr-1" />
                  Repair Template ({rt.type})
                </h4>
                <div className="rounded-lg bg-[var(--dgr-bg)] border border-[var(--dgr-border)] p-3 space-y-2">
                  <div className="flex items-start gap-2">
                    <code className="flex-1 text-[10px] font-mono text-[var(--dgr-text)] break-all">
                      <span className="text-blue-600">{rt.leftHomologyArm}</span>
                      <span className="text-red-600 font-bold">{rt.insertSequence}</span>
                      <span className="text-blue-600">{rt.rightHomologyArm}</span>
                    </code>
                    <button
                      onClick={() => copyToClipboard(rt.sequence, rt.id)}
                      className="shrink-0"
                    >
                      {copiedId === rt.id ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-green-500" />
                      ) : (
                        <Copy className="h-3.5 w-3.5 text-[var(--dgr-text-secondary)] hover:text-accent-500" />
                      )}
                    </button>
                  </div>
                  <p className="text-[9px] text-[var(--dgr-text-secondary)]">
                    Total: {rt.totalLength} bp | HA-L: {rt.leftHomologyArm.length} bp | Insert: {rt.insertSequence.length} bp | HA-R: {rt.rightHomologyArm.length} bp
                  </p>
                </div>
              </div>
            ))}
        </div>
      )}

      {/* Oligo Sequences */}
      {results.oligos.length > 0 && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            <Table2 className="inline h-4 w-4 mr-1.5" />
            Oligo Sequences for Ordering
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--dgr-border)]">
                  <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Name</th>
                  <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Type</th>
                  <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Sequence</th>
                  <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">Length</th>
                  <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">Tm</th>
                  <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">GC%</th>
                  <th className="pb-1 text-center font-medium text-[var(--dgr-text-secondary)]">Copy</th>
                </tr>
              </thead>
              <tbody>
                {results.oligos.map((oligo) => (
                  <tr key={oligo.id} className="border-b border-[var(--dgr-border)] last:border-0">
                    <td className="py-1.5 pr-3 font-medium text-[var(--dgr-text)]">{oligo.name}</td>
                    <td className="py-1.5 pr-3">
                      <span className="rounded bg-surface-100 px-1.5 py-0.5 text-[9px] text-[var(--dgr-text)] dark:bg-surface-800">
                        {oligo.type.replace("_", " ")}
                      </span>
                    </td>
                    <td className="py-1.5 pr-3">
                      <code className="font-mono text-[10px] text-[var(--dgr-text)]">
                        {oligo.sequence}
                      </code>
                    </td>
                    <td className="py-1.5 pr-3 text-right text-[var(--dgr-text)]">{oligo.length}</td>
                    <td className="py-1.5 pr-3 text-right text-[var(--dgr-text)]">
                      {oligo.tm?.toFixed(1) ?? "-"}
                    </td>
                    <td className="py-1.5 pr-3 text-right text-[var(--dgr-text)]">
                      {oligo.gcPercent.toFixed(0)}%
                    </td>
                    <td className="py-1.5 text-center">
                      <button onClick={() => copyToClipboard(oligo.sequence, oligo.id)}>
                        {copiedId === oligo.id ? (
                          <CheckCircle2 className="h-3 w-3 text-green-500" />
                        ) : (
                          <Copy className="h-3 w-3 text-[var(--dgr-text-secondary)] hover:text-accent-500" />
                        )}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Validation Primers */}
      {results.validationPrimers.length > 0 && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            Validation Primer Pairs
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--dgr-border)]">
                  <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Guide</th>
                  <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Forward Primer</th>
                  <th className="pb-1 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">Reverse Primer</th>
                  <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">Product</th>
                  <th className="pb-1 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">Fwd Tm</th>
                  <th className="pb-1 text-right font-medium text-[var(--dgr-text-secondary)]">Rev Tm</th>
                </tr>
              </thead>
              <tbody>
                {results.validationPrimers.map((vp, i) => (
                  <tr key={i} className="border-b border-[var(--dgr-border)] last:border-0">
                    <td className="py-1.5 pr-3 text-[var(--dgr-text)]">
                      {vp.guideId.slice(0, 8)}
                    </td>
                    <td className="py-1.5 pr-3">
                      <div className="flex items-center gap-1">
                        <code className="font-mono text-[10px] text-[var(--dgr-text)]">
                          {vp.forwardPrimer}
                        </code>
                        <button onClick={() => copyToClipboard(vp.forwardPrimer, `fwd-${i}`)}>
                          {copiedId === `fwd-${i}` ? (
                            <CheckCircle2 className="h-2.5 w-2.5 text-green-500" />
                          ) : (
                            <Copy className="h-2.5 w-2.5 text-[var(--dgr-text-secondary)]" />
                          )}
                        </button>
                      </div>
                    </td>
                    <td className="py-1.5 pr-3">
                      <div className="flex items-center gap-1">
                        <code className="font-mono text-[10px] text-[var(--dgr-text)]">
                          {vp.reversePrimer}
                        </code>
                        <button onClick={() => copyToClipboard(vp.reversePrimer, `rev-${i}`)}>
                          {copiedId === `rev-${i}` ? (
                            <CheckCircle2 className="h-2.5 w-2.5 text-green-500" />
                          ) : (
                            <Copy className="h-2.5 w-2.5 text-[var(--dgr-text-secondary)]" />
                          )}
                        </button>
                      </div>
                    </td>
                    <td className="py-1.5 pr-3 text-right text-[var(--dgr-text)]">{vp.productSize} bp</td>
                    <td className="py-1.5 pr-3 text-right text-[var(--dgr-text)]">{vp.forwardTm.toFixed(1)}</td>
                    <td className="py-1.5 text-right text-[var(--dgr-text)]">{vp.reverseTm.toFixed(1)}</td>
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
