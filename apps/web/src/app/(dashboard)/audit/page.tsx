"use client";

import { useState } from "react";
import {
  Shield,
  AlertTriangle,
  Activity,
  Search,
  ChevronLeft,
  ChevronRight,
  Filter,
  Download,
  Clock,
  User,
  Globe,
  Database,
  Bot,
  Key,
  ShieldAlert,
  CheckCircle2,
  XCircle,
  AlertCircle,
  Minus,
} from "lucide-react";
import { useAuditLogs, useAuditSummary, type AuditLogFilters, type AuditLogEntry } from "@/lib/api/audit";

const CATEGORIES = [
  { value: "", label: "All Categories" },
  { value: "authentication", label: "Authentication" },
  { value: "authorization", label: "Authorization" },
  { value: "data_access", label: "Data Access" },
  { value: "data_modification", label: "Data Modification" },
  { value: "mcp_tool_call", label: "MCP Tool Call" },
  { value: "agent_decision", label: "Agent Decision" },
  { value: "admin_action", label: "Admin Action" },
  { value: "security_event", label: "Security Event" },
  { value: "sso_event", label: "SSO Event" },
  { value: "api_key_event", label: "API Key Event" },
  { value: "system_event", label: "System Event" },
];

const RISK_LEVELS = [
  { value: "", label: "All Risk Levels" },
  { value: "critical", label: "Critical" },
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
];

const riskColors: Record<string, string> = {
  critical: "bg-red-100 text-red-800 border-red-200",
  high: "bg-orange-100 text-orange-800 border-orange-200",
  medium: "bg-yellow-100 text-yellow-800 border-yellow-200",
  low: "bg-green-100 text-green-800 border-green-200",
};

const outcomeIcons: Record<string, React.ReactNode> = {
  success: <CheckCircle2 className="w-4 h-4 text-green-500" />,
  failure: <XCircle className="w-4 h-4 text-red-500" />,
  denied: <ShieldAlert className="w-4 h-4 text-orange-500" />,
  error: <AlertCircle className="w-4 h-4 text-red-500" />,
};

const categoryIcons: Record<string, React.ReactNode> = {
  authentication: <Key className="w-4 h-4" />,
  authorization: <Shield className="w-4 h-4" />,
  data_access: <Database className="w-4 h-4" />,
  data_modification: <Database className="w-4 h-4" />,
  mcp_tool_call: <Activity className="w-4 h-4" />,
  agent_decision: <Bot className="w-4 h-4" />,
  admin_action: <User className="w-4 h-4" />,
  security_event: <ShieldAlert className="w-4 h-4" />,
  sso_event: <Globe className="w-4 h-4" />,
  api_key_event: <Key className="w-4 h-4" />,
  system_event: <Activity className="w-4 h-4" />,
};

function SummaryCard({
  title,
  value,
  icon,
  color,
}: {
  title: string;
  value: string | number;
  icon: React.ReactNode;
  color: string;
}) {
  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-secondary)] p-4">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm text-[var(--text-secondary)]">{title}</p>
          <p className="text-2xl font-semibold mt-1">{value}</p>
        </div>
        <div className={`p-3 rounded-lg ${color}`}>{icon}</div>
      </div>
    </div>
  );
}

function LogRow({ entry }: { entry: AuditLogEntry }) {
  const [expanded, setExpanded] = useState(false);
  const time = new Date(entry.created_at).toLocaleString();

  return (
    <>
      <tr
        className="border-b border-[var(--border)] hover:bg-[var(--bg-secondary)] cursor-pointer transition-colors"
        onClick={() => setExpanded(!expanded)}
      >
        <td className="px-4 py-3 text-xs text-[var(--text-secondary)]">
          <div className="flex items-center gap-1.5">
            <Clock className="w-3 h-3" />
            {time}
          </div>
        </td>
        <td className="px-4 py-3">
          <div className="flex items-center gap-1.5">
            {categoryIcons[entry.category] || <Minus className="w-4 h-4" />}
            <span className="text-sm capitalize">{entry.category.replace(/_/g, " ")}</span>
          </div>
        </td>
        <td className="px-4 py-3 text-sm font-mono">{entry.action}</td>
        <td className="px-4 py-3">
          <span className="text-sm">{entry.resource_type}</span>
          {entry.resource_id && (
            <span className="text-xs text-[var(--text-secondary)] ml-1">
              ({entry.resource_id.slice(0, 8)})
            </span>
          )}
        </td>
        <td className="px-4 py-3">
          <div className="flex items-center gap-1.5">
            {outcomeIcons[entry.outcome] || <Minus className="w-4 h-4" />}
            <span className="text-sm capitalize">{entry.outcome}</span>
          </div>
        </td>
        <td className="px-4 py-3">
          <span
            className={`text-xs px-2 py-0.5 rounded-full border ${riskColors[entry.risk_level] || "bg-gray-100 text-gray-800"}`}
          >
            {entry.risk_level}
          </span>
        </td>
        <td className="px-4 py-3 text-xs text-[var(--text-secondary)] font-mono">
          {entry.ip_address || "—"}
        </td>
        <td className="px-4 py-3 text-xs text-[var(--text-secondary)]">
          {entry.duration_ms ? `${entry.duration_ms.toFixed(0)}ms` : "—"}
        </td>
      </tr>
      {expanded && (
        <tr className="bg-[var(--bg-secondary)]">
          <td colSpan={8} className="px-6 py-4">
            <div className="grid grid-cols-2 gap-4 text-sm">
              <div>
                <p className="font-medium mb-1">User ID</p>
                <p className="font-mono text-xs text-[var(--text-secondary)]">
                  {entry.user_id || "System"}
                </p>
              </div>
              <div>
                <p className="font-medium mb-1">User Agent</p>
                <p className="text-xs text-[var(--text-secondary)] truncate max-w-md">
                  {entry.user_agent || "—"}
                </p>
              </div>
              <div className="col-span-2">
                <p className="font-medium mb-1">Details</p>
                <pre className="text-xs bg-[var(--bg-primary)] p-3 rounded border border-[var(--border)] overflow-x-auto">
                  {JSON.stringify(entry.details, null, 2)}
                </pre>
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

export default function AuditLogPage() {
  const [filters, setFilters] = useState<AuditLogFilters>({
    page: 1,
    page_size: 25,
  });
  const [searchTerm, setSearchTerm] = useState("");

  const { data: logs, isLoading: logsLoading } = useAuditLogs(filters);
  const { data: summary } = useAuditSummary();

  const updateFilter = (key: keyof AuditLogFilters, value: string) => {
    setFilters((prev) => ({
      ...prev,
      [key]: value || undefined,
      page: key !== "page" ? 1 : prev.page,
    }));
  };

  return (
    <div className="p-6 max-w-[1600px] mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold flex items-center gap-2">
            <Shield className="w-6 h-6" />
            Audit Log
          </h1>
          <p className="text-[var(--text-secondary)] mt-1">
            Comprehensive audit trail of all data access, tool calls, and admin actions
          </p>
        </div>
        <button className="flex items-center gap-2 px-4 py-2 rounded-lg border border-[var(--border)] hover:bg-[var(--bg-secondary)] transition-colors text-sm">
          <Download className="w-4 h-4" />
          Export CSV
        </button>
      </div>

      {/* Summary Cards */}
      {summary && (
        <div className="grid grid-cols-4 gap-4 mb-6">
          <SummaryCard
            title="Total Events (24h)"
            value={summary.total_events.toLocaleString()}
            icon={<Activity className="w-5 h-5 text-blue-600" />}
            color="bg-blue-50"
          />
          <SummaryCard
            title="Failed Events"
            value={summary.failed_events}
            icon={<XCircle className="w-5 h-5 text-red-600" />}
            color="bg-red-50"
          />
          <SummaryCard
            title="High Risk Events"
            value={
              (summary.by_risk_level?.high || 0) +
              (summary.by_risk_level?.critical || 0)
            }
            icon={<AlertTriangle className="w-5 h-5 text-orange-600" />}
            color="bg-orange-50"
          />
          <SummaryCard
            title="MCP Tool Calls"
            value={summary.by_category?.mcp_tool_call || 0}
            icon={<Bot className="w-5 h-5 text-purple-600" />}
            color="bg-purple-50"
          />
        </div>
      )}

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 mb-4 p-4 rounded-lg bg-[var(--bg-secondary)] border border-[var(--border)]">
        <Filter className="w-4 h-4 text-[var(--text-secondary)]" />
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-secondary)]" />
          <input
            type="text"
            placeholder="Search actions, resources..."
            value={searchTerm}
            onChange={(e) => {
              setSearchTerm(e.target.value);
              updateFilter("action", e.target.value);
            }}
            className="w-full pl-9 pr-3 py-2 text-sm border border-[var(--border)] rounded-md bg-[var(--bg-primary)] focus:outline-none focus:ring-2 focus:ring-blue-500/30"
          />
        </div>
        <select
          value={filters.category || ""}
          onChange={(e) => updateFilter("category", e.target.value)}
          className="px-3 py-2 text-sm border border-[var(--border)] rounded-md bg-[var(--bg-primary)]"
        >
          {CATEGORIES.map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </select>
        <select
          value={filters.risk_level || ""}
          onChange={(e) => updateFilter("risk_level", e.target.value)}
          className="px-3 py-2 text-sm border border-[var(--border)] rounded-md bg-[var(--bg-primary)]"
        >
          {RISK_LEVELS.map((r) => (
            <option key={r.value} value={r.value}>
              {r.label}
            </option>
          ))}
        </select>
        <input
          type="date"
          value={filters.start_date || ""}
          onChange={(e) => updateFilter("start_date", e.target.value)}
          className="px-3 py-2 text-sm border border-[var(--border)] rounded-md bg-[var(--bg-primary)]"
        />
        <input
          type="date"
          value={filters.end_date || ""}
          onChange={(e) => updateFilter("end_date", e.target.value)}
          className="px-3 py-2 text-sm border border-[var(--border)] rounded-md bg-[var(--bg-primary)]"
        />
      </div>

      {/* Table */}
      <div className="border border-[var(--border)] rounded-lg overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="bg-[var(--bg-secondary)] border-b border-[var(--border)]">
              <tr>
                <th className="px-4 py-3 text-left text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                  Time
                </th>
                <th className="px-4 py-3 text-left text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                  Category
                </th>
                <th className="px-4 py-3 text-left text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                  Action
                </th>
                <th className="px-4 py-3 text-left text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                  Resource
                </th>
                <th className="px-4 py-3 text-left text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                  Outcome
                </th>
                <th className="px-4 py-3 text-left text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                  Risk
                </th>
                <th className="px-4 py-3 text-left text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                  IP
                </th>
                <th className="px-4 py-3 text-left text-xs font-medium text-[var(--text-secondary)] uppercase tracking-wider">
                  Duration
                </th>
              </tr>
            </thead>
            <tbody>
              {logsLoading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-12 text-center text-[var(--text-secondary)]">
                    Loading audit logs...
                  </td>
                </tr>
              ) : logs?.items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-12 text-center text-[var(--text-secondary)]">
                    No audit log entries match your filters.
                  </td>
                </tr>
              ) : (
                logs?.items.map((entry) => <LogRow key={entry.id} entry={entry} />)
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        {logs && logs.total > 0 && (
          <div className="flex items-center justify-between px-4 py-3 bg-[var(--bg-secondary)] border-t border-[var(--border)]">
            <p className="text-sm text-[var(--text-secondary)]">
              Showing {(logs.page - 1) * logs.page_size + 1} to{" "}
              {Math.min(logs.page * logs.page_size, logs.total)} of {logs.total.toLocaleString()} entries
            </p>
            <div className="flex items-center gap-2">
              <button
                onClick={() => updateFilter("page", String(logs.page - 1))}
                disabled={logs.page <= 1}
                className="p-2 rounded border border-[var(--border)] hover:bg-[var(--bg-primary)] disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <span className="text-sm px-3">
                Page {logs.page} of {Math.ceil(logs.total / logs.page_size)}
              </span>
              <button
                onClick={() => updateFilter("page", String(logs.page + 1))}
                disabled={!logs.has_more}
                className="p-2 rounded border border-[var(--border)] hover:bg-[var(--bg-primary)] disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
