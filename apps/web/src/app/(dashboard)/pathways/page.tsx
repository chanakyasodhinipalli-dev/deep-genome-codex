"use client";

import { useState, useCallback } from "react";
import {
  GitFork,
  Play,
  Loader2,
  AlertCircle,
  Upload,
  ArrowDownAZ,
  Pill,
  Network,
  Table,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  usePathwayAnalyses,
  usePathwayAnalysis,
  useSubmitPathwayAnalysis,
  ORGANISMS,
  type EnrichmentSource,
} from "@/lib/api/pathways";
import { PathwayGraph } from "@/components/pathway/PathwayGraph";
import { EmptyState } from "@/components/shared/EmptyState";

type Tab = "enrichment" | "network" | "drugs" | "hubs";

export default function PathwaysPage() {
  const [geneInput, setGeneInput] = useState("");
  const [organism, setOrganism] = useState("homo_sapiens");
  const [showForm, setShowForm] = useState(false);
  const [selectedAnalysisId, setSelectedAnalysisId] = useState<string | null>(
    null
  );
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<Tab>("enrichment");

  const { data: analyses, isLoading: listLoading } = usePathwayAnalyses();
  const { data: analysis } = usePathwayAnalysis(selectedAnalysisId ?? "");
  const submitAnalysis = useSubmitPathwayAnalysis();

  const handleSubmit = useCallback(() => {
    const genes = geneInput
      .split(/[\s,;\n]+/)
      .map((g) => g.trim().toUpperCase())
      .filter((g) => g.length > 0);

    if (genes.length === 0) return;

    submitAnalysis.mutate(
      {
        genes,
        organism,
        includeNetwork: true,
      },
      {
        onSuccess: (result) => {
          setSelectedAnalysisId(result.id);
          setShowForm(false);
          setGeneInput("");
        },
      }
    );
  }, [geneInput, organism, submitAnalysis]);

  const handleFileUpload = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = (evt) => {
        const text = evt.target?.result as string;
        if (text) setGeneInput(text);
      };
      reader.readAsText(file);
      e.target.value = "";
    },
    []
  );

  const tabs: { key: Tab; label: string; icon: typeof Table }[] = [
    { key: "enrichment", label: "Enrichment", icon: Table },
    { key: "network", label: "Network", icon: Network },
    { key: "drugs", label: "Drug Targets", icon: Pill },
    { key: "hubs", label: "Hub Genes", icon: ArrowDownAZ },
  ];

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-[var(--dgr-text)]">
            Pathway Analysis
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            Gene set enrichment, interaction networks, and drug target
            identification
          </p>
        </div>
        <button
          onClick={() => setShowForm(!showForm)}
          className="flex items-center gap-1.5 rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white hover:bg-primary-600"
        >
          <Play className="h-4 w-4" />
          New Analysis
        </button>
      </div>

      {/* Input form */}
      {showForm && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6 space-y-5 animate-fade-in">
          <h2 className="text-sm font-semibold text-[var(--dgr-text)]">
            Run Pathway Analysis
          </h2>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label className="text-xs font-medium text-[var(--dgr-text)]">
                Gene List
              </label>
              <label className="flex cursor-pointer items-center gap-1 text-[10px] text-accent-500 hover:text-accent-600">
                <Upload className="h-3 w-3" />
                Upload file
                <input
                  type="file"
                  accept=".txt,.csv,.tsv"
                  onChange={handleFileUpload}
                  className="hidden"
                />
              </label>
            </div>
            <textarea
              value={geneInput}
              onChange={(e) => setGeneInput(e.target.value)}
              placeholder={"TP53\nBRCA1\nEGFR\nMYC\nKRAS\nPTEN\nRB1\nAPC\nVHL\nCDH1"}
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 font-mono text-sm text-[var(--dgr-text)] placeholder-surface-400 focus:border-accent-500 focus:outline-none focus:ring-1 focus:ring-accent-500"
              rows={6}
            />
            <p className="mt-1 text-[10px] text-[var(--dgr-text-secondary)]">
              Enter gene symbols separated by commas, spaces, or newlines
            </p>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--dgr-text)]">
              Organism
            </label>
            <select
              value={organism}
              onChange={(e) => setOrganism(e.target.value)}
              className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-2.5 text-sm text-[var(--dgr-text)] focus:border-accent-500 focus:outline-none focus:ring-1 focus:ring-accent-500"
            >
              {ORGANISMS.map((org) => (
                <option key={org.value} value={org.value}>
                  {org.label}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={handleSubmit}
              disabled={!geneInput.trim() || submitAnalysis.isPending}
              className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
            >
              {submitAnalysis.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Play className="h-4 w-4" />
              )}
              Run Analysis
            </button>
            <button
              onClick={() => setShowForm(false)}
              className="rounded-lg px-4 py-2.5 text-sm font-medium text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
            >
              Cancel
            </button>
          </div>

          {submitAnalysis.isError && (
            <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
              <AlertCircle className="h-4 w-4 shrink-0" />
              Failed to submit analysis. Please try again.
            </div>
          )}
        </div>
      )}

      {/* Analysis list */}
      {listLoading ? (
        <div className="flex items-center justify-center py-12">
          <Loader2 className="h-6 w-6 animate-spin text-accent-500" />
        </div>
      ) : !analyses || analyses.length === 0 ? (
        !showForm && (
          <EmptyState
            icon={GitFork}
            title="No pathway analyses"
            description="Run your first pathway analysis to discover enriched pathways, interaction networks, and drug targets."
            action={{
              label: "New Analysis",
              onClick: () => setShowForm(true),
            }}
          />
        )
      ) : (
        <>
          {/* Analysis selector */}
          {!selectedAnalysisId && (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {analyses.map((a) => (
                <button
                  key={a.id}
                  onClick={() => setSelectedAnalysisId(a.id)}
                  className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4 text-left transition-colors hover:border-accent-300 dark:hover:border-accent-700"
                >
                  <div className="flex items-center gap-2">
                    {a.status === "completed" && (
                      <div className="h-2 w-2 rounded-full bg-green-500" />
                    )}
                    {a.status === "running" && (
                      <Loader2 className="h-3 w-3 animate-spin text-accent-500" />
                    )}
                    {a.status === "failed" && (
                      <div className="h-2 w-2 rounded-full bg-red-500" />
                    )}
                    {a.status === "pending" && (
                      <div className="h-2 w-2 rounded-full bg-surface-400" />
                    )}
                    <span className="text-sm font-medium text-[var(--dgr-text)]">
                      {a.geneCount} genes - {a.organism.replace("_", " ")}
                    </span>
                  </div>
                  <div className="mt-2 flex items-center gap-3 text-[10px] text-[var(--dgr-text-secondary)]">
                    <span>{a.enrichmentCount} enriched pathways</span>
                    <span>{formatDate(a.createdAt)}</span>
                  </div>
                </button>
              ))}
            </div>
          )}

          {/* Analysis results */}
          {selectedAnalysisId && analysis && (
            <div className="space-y-6">
              <button
                onClick={() => setSelectedAnalysisId(null)}
                className="text-sm text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
              >
                &larr; Back to analyses
              </button>

              {analysis.status === "running" || analysis.status === "pending" ? (
                <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[var(--dgr-border)] py-24 text-center">
                  <Loader2 className="h-10 w-10 animate-spin text-accent-500" />
                  <p className="mt-4 text-sm font-medium text-[var(--dgr-text)]">
                    Analysis in progress...
                  </p>
                </div>
              ) : analysis.status === "failed" ? (
                <div className="rounded-xl border border-red-200 bg-red-50 p-6 dark:border-red-800 dark:bg-red-900/20">
                  <p className="text-sm text-red-700 dark:text-red-400">
                    {analysis.errorMessage ?? "Analysis failed."}
                  </p>
                </div>
              ) : (
                <>
                  {/* Tabs */}
                  <div className="flex gap-1 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-1">
                    {tabs.map((tab) => (
                      <button
                        key={tab.key}
                        onClick={() => setActiveTab(tab.key)}
                        className={cn(
                          "flex items-center gap-1.5 rounded-md px-3 py-2 text-xs font-medium transition-colors",
                          activeTab === tab.key
                            ? "bg-white text-[var(--dgr-text)] shadow-sm dark:bg-surface-700"
                            : "text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
                        )}
                      >
                        <tab.icon className="h-3.5 w-3.5" />
                        {tab.label}
                      </button>
                    ))}
                  </div>

                  {/* Enrichment table */}
                  {activeTab === "enrichment" && (
                    <div className="overflow-x-auto rounded-xl border border-[var(--dgr-border)]">
                      <table className="w-full text-xs">
                        <thead>
                          <tr className="border-b border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]">
                            <th className="px-4 py-3 text-left font-semibold text-[var(--dgr-text)]">
                              Pathway
                            </th>
                            <th className="px-4 py-3 text-left font-semibold text-[var(--dgr-text)]">
                              Source
                            </th>
                            <th className="px-4 py-3 text-right font-semibold text-[var(--dgr-text)]">
                              P-value
                            </th>
                            <th className="px-4 py-3 text-right font-semibold text-[var(--dgr-text)]">
                              Adj. P-value
                            </th>
                            <th className="px-4 py-3 text-center font-semibold text-[var(--dgr-text)]">
                              Overlap
                            </th>
                            <th className="w-32 px-4 py-3 text-left font-semibold text-[var(--dgr-text)]">
                              Enrichment
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {analysis.enrichment.map((row) => (
                            <tr
                              key={row.id}
                              className="border-b border-[var(--dgr-border)] last:border-0 hover:bg-surface-50 dark:hover:bg-surface-800/50"
                            >
                              <td className="px-4 py-2.5 font-medium text-[var(--dgr-text)]">
                                {row.pathwayName}
                              </td>
                              <td className="px-4 py-2.5">
                                <span className="rounded bg-surface-100 px-1.5 py-0.5 text-[10px] font-medium text-[var(--dgr-text-secondary)] dark:bg-surface-800">
                                  {row.source}
                                </span>
                              </td>
                              <td className="px-4 py-2.5 text-right font-mono text-[var(--dgr-text)]">
                                {row.pValue.toExponential(2)}
                              </td>
                              <td className="px-4 py-2.5 text-right font-mono text-[var(--dgr-text)]">
                                {row.adjustedPValue.toExponential(2)}
                              </td>
                              <td className="px-4 py-2.5 text-center text-[var(--dgr-text)]">
                                {row.overlapCount}/{row.pathwaySize}
                              </td>
                              <td className="px-4 py-2.5">
                                <div className="flex items-center gap-2">
                                  <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-200 dark:bg-surface-700">
                                    <div
                                      className="h-full rounded-full bg-accent-500"
                                      style={{
                                        width: `${Math.min(
                                          (row.foldEnrichment / 10) * 100,
                                          100
                                        )}%`,
                                      }}
                                    />
                                  </div>
                                  <span className="shrink-0 font-mono text-[var(--dgr-text)]">
                                    {row.foldEnrichment.toFixed(1)}x
                                  </span>
                                </div>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                      {analysis.enrichment.length === 0 && (
                        <div className="py-8 text-center text-sm text-[var(--dgr-text-secondary)]">
                          No enriched pathways found
                        </div>
                      )}
                    </div>
                  )}

                  {/* Network graph */}
                  {activeTab === "network" && (
                    <PathwayGraph
                      nodes={analysis.nodes}
                      edges={analysis.edges}
                      onNodeSelect={setSelectedNodeId}
                      selectedNodeId={selectedNodeId ?? undefined}
                      aiSummary={analysis.aiSummary}
                    />
                  )}

                  {/* Drug targets */}
                  {activeTab === "drugs" && (
                    <div className="space-y-3">
                      {analysis.drugTargets.length === 0 ? (
                        <div className="py-8 text-center text-sm text-[var(--dgr-text-secondary)]">
                          No drug targets identified
                        </div>
                      ) : (
                        analysis.drugTargets.map((dt) => (
                          <div
                            key={dt.id}
                            className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4"
                          >
                            <div className="flex items-center justify-between">
                              <div className="flex items-center gap-2">
                                <Pill className="h-4 w-4 text-amber-500" />
                                <span className="text-sm font-semibold text-[var(--dgr-text)]">
                                  {dt.geneSymbol}
                                </span>
                                <span className="text-xs text-[var(--dgr-text-secondary)]">
                                  {dt.proteinName}
                                </span>
                              </div>
                              <span className="text-xs text-[var(--dgr-text-secondary)]">
                                Druggability:{" "}
                                <span
                                  className={cn(
                                    "font-medium",
                                    dt.druggabilityScore >= 0.7
                                      ? "text-green-600 dark:text-green-400"
                                      : dt.druggabilityScore >= 0.4
                                        ? "text-yellow-600 dark:text-yellow-400"
                                        : "text-red-600 dark:text-red-400"
                                  )}
                                >
                                  {(dt.druggabilityScore * 100).toFixed(0)}%
                                </span>
                              </span>
                            </div>
                            {dt.drugs.length > 0 && (
                              <div className="mt-3 space-y-1.5">
                                {dt.drugs.map((drug, idx) => (
                                  <div
                                    key={idx}
                                    className="flex items-center justify-between rounded-md bg-surface-50 px-3 py-2 dark:bg-surface-800/50"
                                  >
                                    <span className="text-xs font-medium text-[var(--dgr-text)]">
                                      {drug.name}
                                    </span>
                                    <div className="flex items-center gap-2 text-[10px]">
                                      <span
                                        className={cn(
                                          "rounded-full px-1.5 py-0.5 font-medium",
                                          drug.status === "approved"
                                            ? "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400"
                                            : drug.status === "experimental"
                                              ? "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400"
                                              : "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400"
                                        )}
                                      >
                                        {drug.status}
                                      </span>
                                      <span className="text-[var(--dgr-text-secondary)]">
                                        {drug.mechanism}
                                      </span>
                                    </div>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  )}

                  {/* Hub genes */}
                  {activeTab === "hubs" && (
                    <div className="overflow-x-auto rounded-xl border border-[var(--dgr-border)]">
                      <table className="w-full text-xs">
                        <thead>
                          <tr className="border-b border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]">
                            <th className="px-4 py-3 text-left font-semibold text-[var(--dgr-text)]">
                              Rank
                            </th>
                            <th className="px-4 py-3 text-left font-semibold text-[var(--dgr-text)]">
                              Gene
                            </th>
                            <th className="px-4 py-3 text-right font-semibold text-[var(--dgr-text)]">
                              Degree
                            </th>
                            <th className="px-4 py-3 text-right font-semibold text-[var(--dgr-text)]">
                              Betweenness
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {analysis.hubGenes.map((hub, idx) => (
                            <tr
                              key={hub.symbol}
                              className="border-b border-[var(--dgr-border)] last:border-0 hover:bg-surface-50 dark:hover:bg-surface-800/50"
                            >
                              <td className="px-4 py-2.5 text-[var(--dgr-text-secondary)]">
                                {idx + 1}
                              </td>
                              <td className="px-4 py-2.5 font-medium text-[var(--dgr-text)]">
                                {hub.symbol}
                              </td>
                              <td className="px-4 py-2.5 text-right font-mono text-[var(--dgr-text)]">
                                {hub.degree}
                              </td>
                              <td className="px-4 py-2.5 text-right font-mono text-[var(--dgr-text)]">
                                {hub.betweenness.toFixed(4)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                      {analysis.hubGenes.length === 0 && (
                        <div className="py-8 text-center text-sm text-[var(--dgr-text-secondary)]">
                          No hub genes identified
                        </div>
                      )}
                    </div>
                  )}
                </>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
