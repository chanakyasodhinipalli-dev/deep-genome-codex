"use client";

import { useState, useCallback, useMemo } from "react";
import {
  Users,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Loader2,
  AlertCircle,
  X,
  Download,
  Building2,
  Globe,
  Eye,
  Edit3,
  MapPin,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  useDesignPartners,
  useUpdatePartnerStatus,
  useUpdatePartnerNotes,
} from "@/lib/api/partners";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";
import type { DesignPartner } from "@deep-genome-codex/shared-types";

type PartnerStatusFilter = "" | "applied" | "approved" | "active" | "graduated" | "declined";
type RegionFilter = "" | "india" | "us" | "eu" | "apac";

const STATUS_OPTIONS: { value: PartnerStatusFilter; label: string }[] = [
  { value: "", label: "All Status" },
  { value: "applied", label: "Applied" },
  { value: "approved", label: "Approved" },
  { value: "active", label: "Active" },
  { value: "graduated", label: "Graduated" },
  { value: "declined", label: "Declined" },
];

const REGION_OPTIONS: { value: RegionFilter; label: string }[] = [
  { value: "", label: "All Regions" },
  { value: "india", label: "India" },
  { value: "us", label: "United States" },
  { value: "eu", label: "Europe" },
  { value: "apac", label: "Asia-Pacific" },
];

const STATUS_COLORS: Record<string, string> = {
  applied:
    "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
  approved:
    "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
  active:
    "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
  graduated:
    "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400",
  declined:
    "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
};

const STATUS_TRANSITIONS: Record<string, string[]> = {
  applied: ["approved", "declined"],
  approved: ["active", "declined"],
  active: ["graduated"],
  graduated: [],
  declined: ["applied"],
};

export default function AdminPartnersPage() {
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState<PartnerStatusFilter>("");
  const [regionFilter, setRegionFilter] = useState<RegionFilter>("");
  const [selectedPartner, setSelectedPartner] = useState<DesignPartner | null>(
    null
  );
  const [editingNotesId, setEditingNotesId] = useState<string | null>(null);
  const [notesValue, setNotesValue] = useState("");
  const [editingStatusId, setEditingStatusId] = useState<string | null>(null);

  const filters = useMemo(
    () => ({
      status: statusFilter || undefined,
      region: regionFilter || undefined,
    }),
    [statusFilter, regionFilter]
  );

  const { data, isLoading, isError } = useDesignPartners(page, filters);
  const updateStatus = useUpdatePartnerStatus();
  const updateNotes = useUpdatePartnerNotes();

  const handleStatusChange = useCallback(
    (id: string, status: string) => {
      updateStatus.mutate(
        { id, status },
        { onSuccess: () => setEditingStatusId(null) }
      );
    },
    [updateStatus]
  );

  const handleSaveNotes = useCallback(
    (id: string) => {
      updateNotes.mutate(
        { id, notes: notesValue },
        {
          onSuccess: () => {
            setEditingNotesId(null);
            setNotesValue("");
          },
        }
      );
    },
    [notesValue, updateNotes]
  );

  const handleExportCSV = useCallback(() => {
    if (!data?.items.length) return;

    const headers = [
      "Company",
      "Contact",
      "Email",
      "Industry",
      "Region",
      "Status",
      "Start Date",
      "Use Case",
      "Notes",
    ];
    const rows = data.items.map((p) => [
      p.companyName,
      p.contactName,
      p.contactEmail,
      p.industry,
      p.region,
      p.status,
      p.partnershipStartDate ?? "",
      p.useCaseSummary ?? "",
      p.notes ?? "",
    ]);

    const csv = [
      headers.join(","),
      ...rows.map((r) =>
        r.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(",")
      ),
    ].join("\n");

    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `design-partners-${new Date().toISOString().slice(0, 10)}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }, [data]);

  const stats = useMemo(() => {
    if (!data?.items) return { total: 0, active: 0, byRegion: {} as Record<string, number> };
    const all = data.items;
    const byRegion: Record<string, number> = {};
    let active = 0;
    for (const p of all) {
      if (p.status === "active") active++;
      byRegion[p.region] = (byRegion[p.region] || 0) + 1;
    }
    return { total: data.total, active, byRegion };
  }, [data]);

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading partners..." />;
  }

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
            Design Partner Program
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            Manage design partners, track applications, and monitor engagement.
          </p>
        </div>
        <button
          onClick={handleExportCSV}
          disabled={!data?.items.length}
          className="flex items-center gap-2 rounded-lg border border-[var(--dgr-border)] px-4 py-2.5 text-sm font-medium text-[var(--dgr-text)] transition-colors hover:bg-surface-100 disabled:opacity-50 dark:hover:bg-surface-800"
        >
          <Download className="h-4 w-4" />
          Export to CSV
        </button>
      </div>

      {/* Stats cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4">
          <div className="flex items-center gap-3">
            <div className="rounded-lg bg-primary-100 p-2 dark:bg-primary-900/30">
              <Users className="h-5 w-5 text-primary-700 dark:text-primary-400" />
            </div>
            <div>
              <p className="text-xs text-[var(--dgr-text-secondary)]">
                Total Partners
              </p>
              <p className="text-xl font-bold text-[var(--dgr-text)]">
                {stats.total}
              </p>
            </div>
          </div>
        </div>
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4">
          <div className="flex items-center gap-3">
            <div className="rounded-lg bg-green-100 p-2 dark:bg-green-900/30">
              <Building2 className="h-5 w-5 text-green-700 dark:text-green-400" />
            </div>
            <div>
              <p className="text-xs text-[var(--dgr-text-secondary)]">
                Active Partners
              </p>
              <p className="text-xl font-bold text-[var(--dgr-text)]">
                {stats.active}
              </p>
            </div>
          </div>
        </div>
        {Object.entries(stats.byRegion)
          .slice(0, 2)
          .map(([region, count]) => (
            <div
              key={region}
              className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4"
            >
              <div className="flex items-center gap-3">
                <div className="rounded-lg bg-blue-100 p-2 dark:bg-blue-900/30">
                  <Globe className="h-5 w-5 text-blue-700 dark:text-blue-400" />
                </div>
                <div>
                  <p className="text-xs text-[var(--dgr-text-secondary)] capitalize">
                    {region}
                  </p>
                  <p className="text-xl font-bold text-[var(--dgr-text)]">
                    {count}
                  </p>
                </div>
              </div>
            </div>
          ))}
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative">
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as PartnerStatusFilter);
              setPage(1);
            }}
            className="appearance-none rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 pr-8 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
          >
            {STATUS_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <ChevronDown className="absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--dgr-text-secondary)] pointer-events-none" />
        </div>
        <div className="relative">
          <select
            value={regionFilter}
            onChange={(e) => {
              setRegionFilter(e.target.value as RegionFilter);
              setPage(1);
            }}
            className="appearance-none rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 pr-8 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
          >
            {REGION_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <ChevronDown className="absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--dgr-text-secondary)] pointer-events-none" />
        </div>
      </div>

      {/* Error state */}
      {isError && (
        <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
          <AlertCircle className="h-4 w-4 shrink-0" />
          Failed to load partners. Please try again.
        </div>
      )}

      {/* Partners table */}
      {!data || data.items.length === 0 ? (
        <EmptyState
          icon={Users}
          title="No partners found"
          description="No design partners match the current filters."
        />
      ) : (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--dgr-border)] bg-surface-50 dark:bg-surface-900/50">
                  <th className="px-4 py-3 text-left text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Company
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Contact
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Industry
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Region
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Status
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Start Date
                  </th>
                  <th className="px-4 py-3 text-right text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((partner) => (
                  <tr
                    key={partner.id}
                    className="border-b border-[var(--dgr-border)] last:border-0 cursor-pointer hover:bg-surface-50 dark:hover:bg-surface-900/30"
                    onClick={() => setSelectedPartner(partner)}
                  >
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-primary-100 text-xs font-semibold text-primary-700 dark:bg-primary-900/30 dark:text-primary-400">
                          {partner.companyName
                            .split(" ")
                            .map((n) => n[0])
                            .join("")
                            .slice(0, 2)
                            .toUpperCase()}
                        </div>
                        <p className="font-medium text-[var(--dgr-text)]">
                          {partner.companyName}
                        </p>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <div>
                        <p className="text-[var(--dgr-text)]">
                          {partner.contactName}
                        </p>
                        <p className="text-xs text-[var(--dgr-text-secondary)]">
                          {partner.contactEmail}
                        </p>
                      </div>
                    </td>
                    <td className="px-4 py-3 capitalize text-[var(--dgr-text)]">
                      {partner.industry}
                    </td>
                    <td className="px-4 py-3">
                      <span className="inline-flex items-center gap-1 text-[var(--dgr-text)]">
                        <MapPin className="h-3 w-3 text-[var(--dgr-text-secondary)]" />
                        <span className="capitalize">{partner.region}</span>
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      {editingStatusId === partner.id ? (
                        <div
                          className="flex items-center gap-1"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <select
                            defaultValue={partner.status}
                            onChange={(e) =>
                              handleStatusChange(partner.id, e.target.value)
                            }
                            className="rounded border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-2 py-1 text-xs text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none"
                          >
                            <option value={partner.status}>
                              {partner.status}
                            </option>
                            {(STATUS_TRANSITIONS[partner.status] || []).map(
                              (s) => (
                                <option key={s} value={s}>
                                  {s}
                                </option>
                              )
                            )}
                          </select>
                          <button
                            onClick={() => setEditingStatusId(null)}
                            className="rounded p-1 text-[var(--dgr-text-secondary)] hover:bg-surface-100 dark:hover:bg-surface-800"
                          >
                            <X className="h-3 w-3" />
                          </button>
                        </div>
                      ) : (
                        <span
                          className={cn(
                            "rounded-full px-2.5 py-0.5 text-xs font-medium capitalize",
                            STATUS_COLORS[partner.status] || ""
                          )}
                        >
                          {partner.status}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-[var(--dgr-text-secondary)]">
                      {partner.partnershipStartDate
                        ? formatDate(partner.partnershipStartDate)
                        : "--"}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div
                        className="flex items-center justify-end gap-1"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <button
                          onClick={() => setSelectedPartner(partner)}
                          className="rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 dark:hover:bg-surface-800"
                          title="View details"
                        >
                          <Eye className="h-4 w-4" />
                        </button>
                        <button
                          onClick={() => setEditingStatusId(partner.id)}
                          className="rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 dark:hover:bg-surface-800"
                          title="Update status"
                        >
                          <Edit3 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          {data.total > data.pageSize && (
            <div className="flex items-center justify-between border-t border-[var(--dgr-border)] px-4 py-3">
              <p className="text-xs text-[var(--dgr-text-secondary)]">
                Showing {(page - 1) * data.pageSize + 1} to{" "}
                {Math.min(page * data.pageSize, data.total)} of {data.total}
              </p>
              <div className="flex items-center gap-1">
                <button
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                  className="rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 disabled:opacity-50 dark:hover:bg-surface-800"
                >
                  <ChevronLeft className="h-4 w-4" />
                </button>
                <span className="px-2 text-xs text-[var(--dgr-text)]">
                  Page {page}
                </span>
                <button
                  onClick={() => setPage((p) => p + 1)}
                  disabled={page * data.pageSize >= data.total}
                  className="rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 disabled:opacity-50 dark:hover:bg-surface-800"
                >
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Partner Detail Modal */}
      {selectedPartner && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 animate-fade-in">
          <div className="relative w-full max-w-2xl max-h-[85vh] overflow-y-auto rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6 shadow-2xl animate-slide-up">
            <button
              onClick={() => {
                setSelectedPartner(null);
                setEditingNotesId(null);
              }}
              className="absolute right-4 top-4 rounded-lg p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 dark:hover:bg-surface-800"
            >
              <X className="h-5 w-5" />
            </button>

            <div className="flex items-center gap-4 mb-6">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-primary-100 text-lg font-bold text-primary-700 dark:bg-primary-900/30 dark:text-primary-400">
                {selectedPartner.companyName
                  .split(" ")
                  .map((n) => n[0])
                  .join("")
                  .slice(0, 2)
                  .toUpperCase()}
              </div>
              <div>
                <h2 className="text-lg font-semibold text-[var(--dgr-text)]">
                  {selectedPartner.companyName}
                </h2>
                <span
                  className={cn(
                    "rounded-full px-2.5 py-0.5 text-xs font-medium capitalize",
                    STATUS_COLORS[selectedPartner.status] || ""
                  )}
                >
                  {selectedPartner.status}
                </span>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4 mb-6">
              <div>
                <p className="text-xs text-[var(--dgr-text-secondary)]">
                  Contact Name
                </p>
                <p className="text-sm font-medium text-[var(--dgr-text)]">
                  {selectedPartner.contactName}
                </p>
              </div>
              <div>
                <p className="text-xs text-[var(--dgr-text-secondary)]">
                  Email
                </p>
                <p className="text-sm font-medium text-[var(--dgr-text)]">
                  {selectedPartner.contactEmail}
                </p>
              </div>
              <div>
                <p className="text-xs text-[var(--dgr-text-secondary)]">
                  Industry
                </p>
                <p className="text-sm font-medium capitalize text-[var(--dgr-text)]">
                  {selectedPartner.industry}
                </p>
              </div>
              <div>
                <p className="text-xs text-[var(--dgr-text-secondary)]">
                  Company Size
                </p>
                <p className="text-sm font-medium text-[var(--dgr-text)]">
                  {selectedPartner.companySize}
                </p>
              </div>
              <div>
                <p className="text-xs text-[var(--dgr-text-secondary)]">
                  Region
                </p>
                <p className="text-sm font-medium capitalize text-[var(--dgr-text)]">
                  {selectedPartner.region}
                </p>
              </div>
              <div>
                <p className="text-xs text-[var(--dgr-text-secondary)]">
                  Partnership Start
                </p>
                <p className="text-sm font-medium text-[var(--dgr-text)]">
                  {selectedPartner.partnershipStartDate
                    ? formatDate(selectedPartner.partnershipStartDate)
                    : "Not started"}
                </p>
              </div>
            </div>

            {/* Use Case */}
            {selectedPartner.useCaseSummary && (
              <div className="mb-6">
                <p className="text-xs text-[var(--dgr-text-secondary)] mb-1">
                  Use Case Summary
                </p>
                <div className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] p-3 text-sm text-[var(--dgr-text)]">
                  {selectedPartner.useCaseSummary}
                </div>
              </div>
            )}

            {/* Notes */}
            <div className="mb-6">
              <div className="flex items-center justify-between mb-1">
                <p className="text-xs text-[var(--dgr-text-secondary)]">
                  Notes
                </p>
                {editingNotesId !== selectedPartner.id && (
                  <button
                    onClick={() => {
                      setEditingNotesId(selectedPartner.id);
                      setNotesValue(selectedPartner.notes || "");
                    }}
                    className="text-xs text-primary-600 hover:text-primary-500"
                  >
                    Edit
                  </button>
                )}
              </div>
              {editingNotesId === selectedPartner.id ? (
                <div className="space-y-2">
                  <textarea
                    value={notesValue}
                    onChange={(e) => setNotesValue(e.target.value)}
                    rows={4}
                    className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                    placeholder="Add notes about this partner..."
                  />
                  <div className="flex justify-end gap-2">
                    <button
                      onClick={() => setEditingNotesId(null)}
                      className="rounded-lg border border-[var(--dgr-border)] px-3 py-1.5 text-xs font-medium text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
                    >
                      Cancel
                    </button>
                    <button
                      onClick={() => handleSaveNotes(selectedPartner.id)}
                      disabled={updateNotes.isPending}
                      className="rounded-lg bg-primary-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-600 disabled:opacity-50"
                    >
                      {updateNotes.isPending ? (
                        <Loader2 className="inline h-3 w-3 animate-spin mr-1" />
                      ) : null}
                      Save Notes
                    </button>
                  </div>
                </div>
              ) : (
                <div className="rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] p-3 text-sm text-[var(--dgr-text)]">
                  {selectedPartner.notes || "No notes yet."}
                </div>
              )}
            </div>

            {/* Status actions */}
            <div className="flex items-center gap-2 pt-4 border-t border-[var(--dgr-border)]">
              <span className="text-xs text-[var(--dgr-text-secondary)] mr-2">
                Update Status:
              </span>
              {(STATUS_TRANSITIONS[selectedPartner.status] || []).map(
                (nextStatus) => (
                  <button
                    key={nextStatus}
                    onClick={() =>
                      handleStatusChange(selectedPartner.id, nextStatus)
                    }
                    disabled={updateStatus.isPending}
                    className={cn(
                      "rounded-lg px-3 py-1.5 text-xs font-medium capitalize transition-colors disabled:opacity-50",
                      nextStatus === "declined"
                        ? "border border-red-300 text-red-600 hover:bg-red-50 dark:border-red-700 dark:text-red-400 dark:hover:bg-red-900/20"
                        : "border border-primary-300 text-primary-600 hover:bg-primary-50 dark:border-primary-700 dark:text-primary-400 dark:hover:bg-primary-900/20"
                    )}
                  >
                    {updateStatus.isPending ? (
                      <Loader2 className="inline h-3 w-3 animate-spin mr-1" />
                    ) : null}
                    {nextStatus}
                  </button>
                )
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
