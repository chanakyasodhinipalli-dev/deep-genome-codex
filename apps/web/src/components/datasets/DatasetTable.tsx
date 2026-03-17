"use client";

import { useState, useMemo } from "react";
import { useRouter } from "next/navigation";
import {
  ChevronDown,
  ChevronUp,
  MoreHorizontal,
  Trash2,
  Download,
  Eye,
} from "lucide-react";
import { cn, formatBytes, formatDate } from "@/lib/utils";
import { type Dataset, useDeleteDataset } from "@/lib/api/datasets";

interface DatasetTableProps {
  datasets: Dataset[];
  formatFilter: string;
  statusFilter: string;
}

type SortKey = "name" | "format" | "size" | "status" | "createdAt";
type SortDir = "asc" | "desc";

const statusStyles: Record<string, string> = {
  uploading:
    "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
  processing:
    "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
  ready:
    "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
  error: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
};

const formatStyles: Record<string, string> = {
  fasta:
    "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400",
  fastq:
    "bg-indigo-100 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-400",
  vcf: "bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400",
  csv: "bg-teal-100 text-teal-700 dark:bg-teal-900/30 dark:text-teal-400",
  tsv: "bg-cyan-100 text-cyan-700 dark:bg-cyan-900/30 dark:text-cyan-400",
  bam: "bg-pink-100 text-pink-700 dark:bg-pink-900/30 dark:text-pink-400",
  bed: "bg-lime-100 text-lime-700 dark:bg-lime-900/30 dark:text-lime-400",
  gff: "bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400",
};

export function DatasetTable({
  datasets,
  formatFilter,
  statusFilter,
}: DatasetTableProps) {
  const router = useRouter();
  const deleteDataset = useDeleteDataset();
  const [sortKey, setSortKey] = useState<SortKey>("createdAt");
  const [sortDir, setSortDir] = useState<SortDir>("desc");
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);

  const filtered = useMemo(() => {
    let result = [...datasets];
    if (formatFilter) {
      result = result.filter((d) => d.format === formatFilter);
    }
    if (statusFilter) {
      result = result.filter((d) => d.status === statusFilter);
    }
    result.sort((a, b) => {
      let cmp = 0;
      if (sortKey === "name") cmp = a.name.localeCompare(b.name);
      else if (sortKey === "format") cmp = a.format.localeCompare(b.format);
      else if (sortKey === "size") cmp = a.size - b.size;
      else if (sortKey === "status") cmp = a.status.localeCompare(b.status);
      else if (sortKey === "createdAt")
        cmp =
          new Date(a.createdAt).getTime() - new Date(b.createdAt).getTime();
      return sortDir === "asc" ? cmp : -cmp;
    });
    return result;
  }, [datasets, formatFilter, statusFilter, sortKey, sortDir]);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("asc");
    }
  };

  const toggleSelectAll = () => {
    if (selectedIds.size === filtered.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(filtered.map((d) => d.id)));
    }
  };

  const toggleSelect = (id: string) => {
    const next = new Set(selectedIds);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelectedIds(next);
  };

  const SortIcon = ({ column }: { column: SortKey }) => {
    if (sortKey !== column)
      return <ChevronDown className="h-3.5 w-3.5 opacity-30" />;
    return sortDir === "asc" ? (
      <ChevronUp className="h-3.5 w-3.5" />
    ) : (
      <ChevronDown className="h-3.5 w-3.5" />
    );
  };

  return (
    <div className="overflow-x-auto rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-[var(--dgr-border)] bg-surface-50 dark:bg-surface-800/50">
            <th className="w-10 px-4 py-3">
              <input
                type="checkbox"
                checked={
                  selectedIds.size === filtered.length && filtered.length > 0
                }
                onChange={toggleSelectAll}
                className="h-4 w-4 rounded border-surface-300 text-primary-600 focus:ring-primary-500"
              />
            </th>
            {(
              [
                ["name", "Name"],
                ["format", "Format"],
                ["size", "Size"],
                ["status", "Status"],
                ["createdAt", "Created"],
              ] as const
            ).map(([key, label]) => (
              <th
                key={key}
                className="cursor-pointer px-4 py-3 text-left font-medium text-[var(--dgr-text-secondary)] select-none"
                onClick={() => toggleSort(key)}
              >
                <span className="inline-flex items-center gap-1">
                  {label}
                  <SortIcon column={key} />
                </span>
              </th>
            ))}
            <th className="w-16 px-4 py-3" />
          </tr>
        </thead>
        <tbody className="divide-y divide-[var(--dgr-border)]">
          {filtered.map((dataset) => (
            <tr
              key={dataset.id}
              className="cursor-pointer transition-colors hover:bg-surface-50 dark:hover:bg-surface-800/50"
              onClick={() => router.push(`/datasets/${dataset.id}`)}
            >
              <td className="px-4 py-3" onClick={(e) => e.stopPropagation()}>
                <input
                  type="checkbox"
                  checked={selectedIds.has(dataset.id)}
                  onChange={() => toggleSelect(dataset.id)}
                  className="h-4 w-4 rounded border-surface-300 text-primary-600 focus:ring-primary-500"
                />
              </td>
              <td className="px-4 py-3">
                <p className="font-medium text-[var(--dgr-text)]">
                  {dataset.name}
                </p>
                {dataset.description && (
                  <p className="mt-0.5 text-xs text-[var(--dgr-text-secondary)] line-clamp-1">
                    {dataset.description}
                  </p>
                )}
              </td>
              <td className="px-4 py-3">
                <span
                  className={cn(
                    "inline-flex rounded-full px-2 py-0.5 text-xs font-medium",
                    formatStyles[dataset.format] ||
                      "bg-surface-100 text-surface-600"
                  )}
                >
                  {dataset.format.toUpperCase()}
                </span>
              </td>
              <td className="px-4 py-3 text-[var(--dgr-text-secondary)]">
                {formatBytes(dataset.size)}
              </td>
              <td className="px-4 py-3">
                <span
                  className={cn(
                    "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium capitalize",
                    statusStyles[dataset.status]
                  )}
                >
                  {dataset.status}
                </span>
              </td>
              <td className="px-4 py-3 text-[var(--dgr-text-secondary)]">
                {formatDate(dataset.createdAt)}
              </td>
              <td className="px-4 py-3" onClick={(e) => e.stopPropagation()}>
                <div className="relative">
                  <button
                    onClick={() =>
                      setOpenMenuId(
                        openMenuId === dataset.id ? null : dataset.id
                      )
                    }
                    className="rounded-lg p-1.5 text-[var(--dgr-text-secondary)] transition-colors hover:bg-surface-100 dark:hover:bg-surface-700"
                  >
                    <MoreHorizontal className="h-4 w-4" />
                  </button>
                  {openMenuId === dataset.id && (
                    <div className="absolute right-0 top-full z-10 mt-1 w-40 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] py-1 shadow-lg">
                      <button
                        onClick={() => {
                          router.push(`/datasets/${dataset.id}`);
                          setOpenMenuId(null);
                        }}
                        className="flex w-full items-center gap-2 px-3 py-2 text-sm text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
                      >
                        <Eye className="h-4 w-4" /> View
                      </button>
                      <button
                        onClick={() => setOpenMenuId(null)}
                        className="flex w-full items-center gap-2 px-3 py-2 text-sm text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
                      >
                        <Download className="h-4 w-4" /> Download
                      </button>
                      <button
                        onClick={() => {
                          deleteDataset.mutate(dataset.id);
                          setOpenMenuId(null);
                        }}
                        className="flex w-full items-center gap-2 px-3 py-2 text-sm text-red-600 hover:bg-surface-100 dark:hover:bg-surface-800"
                      >
                        <Trash2 className="h-4 w-4" /> Delete
                      </button>
                    </div>
                  )}
                </div>
              </td>
            </tr>
          ))}
          {filtered.length === 0 && (
            <tr>
              <td
                colSpan={7}
                className="px-4 py-12 text-center text-sm text-[var(--dgr-text-secondary)]"
              >
                No datasets found matching your filters.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
