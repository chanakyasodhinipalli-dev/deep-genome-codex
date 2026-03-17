"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import {
  type SequenceSearchResult,
  type BlastResult,
  type SequenceAnnotation,
} from "@/lib/api/sequences";
import { Spinner } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";
import { Search, AlignLeft, FileText } from "lucide-react";

type Tab = "search" | "blast" | "annotations";

interface ResultsPanelProps {
  searchResults: SequenceSearchResult[] | null;
  blastResults: BlastResult[] | null;
  annotation: SequenceAnnotation | null;
  isSearching: boolean;
  isBlasting: boolean;
  isAnnotating: boolean;
  className?: string;
}

export function ResultsPanel({
  searchResults,
  blastResults,
  annotation,
  isSearching,
  isBlasting,
  isAnnotating,
  className,
}: ResultsPanelProps) {
  const [activeTab, setActiveTab] = useState<Tab>("search");

  const tabs: { id: Tab; label: string; icon: typeof Search }[] = [
    { id: "search", label: "Search Results", icon: Search },
    { id: "blast", label: "BLAST", icon: AlignLeft },
    { id: "annotations", label: "Annotations", icon: FileText },
  ];

  return (
    <div className={cn("flex flex-col", className)}>
      {/* Tab bar */}
      <div className="flex border-b border-[var(--dgr-border)] bg-surface-50 dark:bg-surface-800/50">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={cn(
              "flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-medium transition-colors",
              activeTab === tab.id
                ? "border-accent-500 text-accent-600 dark:text-accent-400"
                : "border-transparent text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
            )}
          >
            <tab.icon className="h-4 w-4" />
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab content */}
      <div className="flex-1 overflow-auto p-4 scrollbar-thin">
        {activeTab === "search" && (
          <SearchResultsTab results={searchResults} isLoading={isSearching} />
        )}
        {activeTab === "blast" && (
          <BlastResultsTab results={blastResults} isLoading={isBlasting} />
        )}
        {activeTab === "annotations" && (
          <AnnotationsTab annotation={annotation} isLoading={isAnnotating} />
        )}
      </div>
    </div>
  );
}

function SearchResultsTab({
  results,
  isLoading,
}: {
  results: SequenceSearchResult[] | null;
  isLoading: boolean;
}) {
  if (isLoading) {
    return <Spinner className="mx-auto mt-12 h-8 w-8" />;
  }

  if (!results) {
    return (
      <EmptyState
        icon={Search}
        title="No search results yet"
        description="Paste a sequence and click 'Search Similar' to find homologous sequences."
      />
    );
  }

  if (results.length === 0) {
    return (
      <EmptyState
        icon={Search}
        title="No matches found"
        description="Try a different sequence or adjust search parameters."
      />
    );
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-[var(--dgr-border)]">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-[var(--dgr-border)] bg-surface-50 dark:bg-surface-800/50">
            <th className="px-3 py-2.5 text-left font-medium text-[var(--dgr-text-secondary)]">
              Accession
            </th>
            <th className="px-3 py-2.5 text-left font-medium text-[var(--dgr-text-secondary)]">
              Name
            </th>
            <th className="px-3 py-2.5 text-left font-medium text-[var(--dgr-text-secondary)]">
              Organism
            </th>
            <th className="px-3 py-2.5 text-right font-medium text-[var(--dgr-text-secondary)]">
              Identity
            </th>
            <th className="px-3 py-2.5 text-right font-medium text-[var(--dgr-text-secondary)]">
              E-value
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[var(--dgr-border)]">
          {results.map((result, idx) => (
            <tr
              key={idx}
              className="transition-colors hover:bg-surface-50 dark:hover:bg-surface-800/50"
            >
              <td className="px-3 py-2.5 font-mono text-xs text-accent-600 dark:text-accent-400">
                {result.accession}
              </td>
              <td className="px-3 py-2.5 text-[var(--dgr-text)]">
                {result.name}
              </td>
              <td className="px-3 py-2.5 italic text-[var(--dgr-text-secondary)]">
                {result.organism}
              </td>
              <td className="px-3 py-2.5 text-right">
                <span
                  className={cn(
                    "font-medium",
                    result.identityPercent >= 90
                      ? "text-green-600 dark:text-green-400"
                      : result.identityPercent >= 70
                        ? "text-yellow-600 dark:text-yellow-400"
                        : "text-[var(--dgr-text)]"
                  )}
                >
                  {result.identityPercent.toFixed(1)}%
                </span>
              </td>
              <td className="px-3 py-2.5 text-right font-mono text-xs text-[var(--dgr-text-secondary)]">
                {result.eValue.toExponential(1)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function BlastResultsTab({
  results,
  isLoading,
}: {
  results: BlastResult[] | null;
  isLoading: boolean;
}) {
  if (isLoading) {
    return <Spinner className="mx-auto mt-12 h-8 w-8" />;
  }

  if (!results) {
    return (
      <EmptyState
        icon={AlignLeft}
        title="No BLAST results yet"
        description="Paste a sequence and click 'Run BLAST' to find alignments."
      />
    );
  }

  if (results.length === 0) {
    return (
      <EmptyState
        icon={AlignLeft}
        title="No alignments found"
        description="Try a different sequence or adjust BLAST parameters."
      />
    );
  }

  return (
    <div className="space-y-4">
      {results.map((result, idx) => (
        <div
          key={idx}
          className="rounded-lg border border-[var(--dgr-border)] p-4"
        >
          <div className="mb-3 flex items-center justify-between">
            <div>
              <span className="font-mono text-xs text-accent-600 dark:text-accent-400">
                {result.accession}
              </span>
              <span className="mx-2 text-surface-300">|</span>
              <span className="text-sm font-medium text-[var(--dgr-text)]">
                {result.name}
              </span>
            </div>
            <div className="flex items-center gap-3 text-xs text-[var(--dgr-text-secondary)]">
              <span>Score: {result.score}</span>
              <span>E-value: {result.eValue.toExponential(1)}</span>
              <span>Identity: {result.identityPercent.toFixed(1)}%</span>
            </div>
          </div>

          <div className="overflow-x-auto rounded-md bg-surface-50 p-3 font-mono text-xs dark:bg-surface-800/50">
            <div className="space-y-0.5">
              <div className="text-[var(--dgr-text-secondary)]">
                Query {"  "}
                {result.queryStart.toString().padStart(5)}{" "}
                <span className="text-[var(--dgr-text)]">
                  {result.query}
                </span>{" "}
                {result.queryEnd}
              </div>
              <div className="text-surface-400 dark:text-surface-500">
                {"             "}
                {result.alignmentString}
              </div>
              <div className="text-[var(--dgr-text-secondary)]">
                Sbjct {"  "}
                {result.subjectStart.toString().padStart(5)}{" "}
                <span className="text-[var(--dgr-text)]">
                  {result.subject}
                </span>{" "}
                {result.subjectEnd}
              </div>
            </div>
          </div>

          <p className="mt-2 text-xs italic text-[var(--dgr-text-secondary)]">
            {result.organism}
          </p>
        </div>
      ))}
    </div>
  );
}

function AnnotationsTab({
  annotation,
  isLoading,
}: {
  annotation: SequenceAnnotation | null;
  isLoading: boolean;
}) {
  if (isLoading) {
    return <Spinner className="mx-auto mt-12 h-8 w-8" />;
  }

  if (!annotation) {
    return (
      <EmptyState
        icon={FileText}
        title="No annotations yet"
        description="Paste a sequence and click 'Annotate' to view sequence properties."
      />
    );
  }

  const properties = [
    { label: "Sequence Type", value: annotation.sequenceType.toUpperCase() },
    { label: "Length", value: `${annotation.sequenceLength} residues` },
    {
      label: "Molecular Weight",
      value: `${annotation.molecularWeight.toFixed(2)} Da`,
    },
    {
      label: "Isoelectric Point (pI)",
      value: annotation.isoelectricPoint.toFixed(2),
    },
    ...(annotation.gcContent !== undefined
      ? [{ label: "GC Content", value: `${(annotation.gcContent * 100).toFixed(1)}%` }]
      : []),
    ...(annotation.extinctionCoefficient !== undefined
      ? [
          {
            label: "Extinction Coefficient",
            value: `${annotation.extinctionCoefficient} M^-1 cm^-1`,
          },
        ]
      : []),
    ...(annotation.instabilityIndex !== undefined
      ? [
          {
            label: "Instability Index",
            value: annotation.instabilityIndex.toFixed(2),
          },
        ]
      : []),
    ...(annotation.gravy !== undefined
      ? [{ label: "GRAVY", value: annotation.gravy.toFixed(3) }]
      : []),
  ];

  return (
    <div className="space-y-6">
      <div className="rounded-lg border border-[var(--dgr-border)]">
        <div className="border-b border-[var(--dgr-border)] bg-surface-50 px-4 py-2.5 dark:bg-surface-800/50">
          <h3 className="text-sm font-medium text-[var(--dgr-text)]">
            Sequence Properties
          </h3>
        </div>
        <div className="divide-y divide-[var(--dgr-border)]">
          {properties.map((prop) => (
            <div
              key={prop.label}
              className="flex items-center justify-between px-4 py-2.5"
            >
              <span className="text-sm text-[var(--dgr-text-secondary)]">
                {prop.label}
              </span>
              <span className="text-sm font-medium text-[var(--dgr-text)]">
                {prop.value}
              </span>
            </div>
          ))}
        </div>
      </div>

      {annotation.composition &&
        Object.keys(annotation.composition).length > 0 && (
          <div className="rounded-lg border border-[var(--dgr-border)]">
            <div className="border-b border-[var(--dgr-border)] bg-surface-50 px-4 py-2.5 dark:bg-surface-800/50">
              <h3 className="text-sm font-medium text-[var(--dgr-text)]">
                Composition
              </h3>
            </div>
            <div className="grid grid-cols-4 gap-px bg-[var(--dgr-border)]">
              {Object.entries(annotation.composition).map(
                ([residue, data]) => (
                  <div
                    key={residue}
                    className="flex flex-col items-center bg-[var(--dgr-bg-secondary)] px-2 py-2"
                  >
                    <span className="font-mono text-sm font-bold text-[var(--dgr-text)]">
                      {residue}
                    </span>
                    <span className="text-xs text-[var(--dgr-text-secondary)]">
                      {data.count} ({data.percent.toFixed(1)}%)
                    </span>
                  </div>
                )
              )}
            </div>
          </div>
        )}
    </div>
  );
}
