"use client";

import { useState } from "react";
import { Database, Plus, Filter } from "lucide-react";
import { useDatasets } from "@/lib/api/datasets";
import { DatasetTable } from "@/components/datasets/DatasetTable";
import { UploadModal } from "@/components/datasets/UploadModal";
import { EmptyState } from "@/components/shared/EmptyState";
import { LoadingScreen } from "@/components/shared/LoadingScreen";

const formats = ["fasta", "fastq", "vcf", "csv", "tsv", "bam", "bed", "gff"];
const statuses = ["uploading", "processing", "ready", "error"];

export default function DatasetsPage() {
  const { data: datasets, isLoading } = useDatasets();
  const [showUpload, setShowUpload] = useState(false);
  const [formatFilter, setFormatFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading datasets..." />;
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
            Datasets
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            Manage your genomic and proteomic data files.
          </p>
        </div>
        <button
          onClick={() => setShowUpload(true)}
          className="flex items-center gap-2 rounded-lg bg-primary-700 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-primary-600"
        >
          <Plus className="h-4 w-4" />
          Upload Dataset
        </button>
      </div>

      {/* Filters */}
      <div className="flex items-center gap-3">
        <Filter className="h-4 w-4 text-[var(--dgr-text-secondary)]" />
        <select
          value={formatFilter}
          onChange={(e) => setFormatFilter(e.target.value)}
          className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none"
        >
          <option value="">All Formats</option>
          {formats.map((f) => (
            <option key={f} value={f}>
              {f.toUpperCase()}
            </option>
          ))}
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-1.5 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none"
        >
          <option value="">All Statuses</option>
          {statuses.map((s) => (
            <option key={s} value={s}>
              {s.charAt(0).toUpperCase() + s.slice(1)}
            </option>
          ))}
        </select>
        {(formatFilter || statusFilter) && (
          <button
            onClick={() => {
              setFormatFilter("");
              setStatusFilter("");
            }}
            className="text-xs font-medium text-accent-600 hover:underline dark:text-accent-400"
          >
            Clear filters
          </button>
        )}
      </div>

      {!datasets || datasets.length === 0 ? (
        <EmptyState
          icon={Database}
          title="No datasets yet"
          description="Upload your first dataset to start analyzing genomic data."
          action={{
            label: "Upload Dataset",
            onClick: () => setShowUpload(true),
          }}
        />
      ) : (
        <DatasetTable
          datasets={datasets}
          formatFilter={formatFilter}
          statusFilter={statusFilter}
        />
      )}

      {showUpload && <UploadModal onClose={() => setShowUpload(false)} />}
    </div>
  );
}
