"use client";

import { useState, useEffect } from "react";
import {
  Shield,
  Key,
  Lock,
  Clock,
  Globe,
  AlertTriangle,
  CheckCircle2,
  Save,
  RefreshCw,
  Fingerprint,
  Network,
  Database,
  FileWarning,
  ShieldCheck,
  Users,
  Zap,
} from "lucide-react";
import {
  useSecurityPolicy,
  useUpdateSecurityPolicy,
  useBreachIncidents,
  useVendorAssessments,
  type SecurityPolicy,
} from "@/lib/api/admin";

function Section({
  title,
  description,
  icon,
  children,
}: {
  title: string;
  description: string;
  icon: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-secondary)]">
      <div className="p-5 border-b border-[var(--border)]">
        <h3 className="font-medium flex items-center gap-2">
          {icon}
          {title}
        </h3>
        <p className="text-sm text-[var(--text-secondary)] mt-1">{description}</p>
      </div>
      <div className="p-5 space-y-4">{children}</div>
    </div>
  );
}

function Toggle({
  label,
  checked,
  onChange,
  description,
}: {
  label: string;
  checked: boolean;
  onChange: (v: boolean) => void;
  description?: string;
}) {
  return (
    <div className="flex items-start justify-between">
      <div>
        <p className="text-sm font-medium">{label}</p>
        {description && (
          <p className="text-xs text-[var(--text-secondary)] mt-0.5">{description}</p>
        )}
      </div>
      <button
        onClick={() => onChange(!checked)}
        className={`relative w-10 h-5 rounded-full transition-colors ${
          checked ? "bg-blue-600" : "bg-gray-300"
        }`}
      >
        <span
          className={`absolute top-0.5 left-0.5 w-4 h-4 rounded-full bg-white transition-transform ${
            checked ? "translate-x-5" : ""
          }`}
        />
      </button>
    </div>
  );
}

function NumberInput({
  label,
  value,
  onChange,
  min,
  max,
  description,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
  min?: number;
  max?: number;
  description?: string;
}) {
  return (
    <div>
      <label className="block text-sm font-medium mb-1">{label}</label>
      {description && (
        <p className="text-xs text-[var(--text-secondary)] mb-2">{description}</p>
      )}
      <input
        type="number"
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        min={min}
        max={max}
        className="w-full px-3 py-2 border border-[var(--border)] rounded-md bg-[var(--bg-primary)] text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/30"
      />
    </div>
  );
}

const severityColors: Record<string, string> = {
  critical: "bg-red-100 text-red-800",
  high: "bg-orange-100 text-orange-800",
  medium: "bg-yellow-100 text-yellow-800",
  low: "bg-green-100 text-green-800",
};

const statusColors: Record<string, string> = {
  detected: "bg-red-100 text-red-800",
  investigating: "bg-orange-100 text-orange-800",
  contained: "bg-yellow-100 text-yellow-800",
  resolved: "bg-green-100 text-green-800",
  closed: "bg-gray-100 text-gray-800",
};

const vendorStatusColors: Record<string, string> = {
  approved: "bg-green-100 text-green-800",
  conditionally_approved: "bg-yellow-100 text-yellow-800",
  pending_review: "bg-blue-100 text-blue-800",
  rejected: "bg-red-100 text-red-800",
};

export default function SecuritySettingsPage() {
  const { data: policy, isLoading } = useSecurityPolicy();
  const updateMutation = useUpdateSecurityPolicy();
  const { data: incidents } = useBreachIncidents();
  const { data: vendors } = useVendorAssessments();

  const [form, setForm] = useState<Partial<SecurityPolicy>>({});
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (policy) setForm(policy);
  }, [policy]);

  const updateField = <K extends keyof SecurityPolicy>(key: K, value: SecurityPolicy[K]) => {
    setForm((prev) => ({ ...prev, [key]: value }));
    setSaved(false);
  };

  const handleSave = () => {
    updateMutation.mutate(form, {
      onSuccess: () => {
        setSaved(true);
        setTimeout(() => setSaved(false), 3000);
      },
    });
  };

  if (isLoading) {
    return (
      <div className="p-6 text-center text-[var(--text-secondary)]">
        Loading security settings...
      </div>
    );
  }

  return (
    <div className="p-6 max-w-[1200px] mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold flex items-center gap-2">
            <Shield className="w-6 h-6" />
            Security Settings
          </h1>
          <p className="text-[var(--text-secondary)] mt-1">
            Configure security policies, access controls, and compliance settings
          </p>
        </div>
        <button
          onClick={handleSave}
          disabled={updateMutation.isPending}
          className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors text-sm disabled:opacity-50"
        >
          {saved ? (
            <>
              <CheckCircle2 className="w-4 h-4" /> Saved
            </>
          ) : updateMutation.isPending ? (
            <>
              <RefreshCw className="w-4 h-4 animate-spin" /> Saving...
            </>
          ) : (
            <>
              <Save className="w-4 h-4" /> Save Changes
            </>
          )}
        </button>
      </div>

      <div className="grid gap-6">
        {/* Authentication */}
        <Section
          title="Authentication"
          description="Configure multi-factor authentication and password policies"
          icon={<Fingerprint className="w-5 h-5" />}
        >
          <Toggle
            label="Require Multi-Factor Authentication"
            checked={form.mfa_required ?? false}
            onChange={(v) => updateField("mfa_required", v)}
            description="Enforce MFA for all users in your organization"
          />
          <NumberInput
            label="Minimum Password Length"
            value={form.password_min_length ?? 12}
            onChange={(v) => updateField("password_min_length", v)}
            min={8}
            max={64}
          />
          <Toggle
            label="Require Uppercase Letters"
            checked={form.password_require_uppercase ?? true}
            onChange={(v) => updateField("password_require_uppercase", v)}
          />
          <Toggle
            label="Require Numbers"
            checked={form.password_require_number ?? true}
            onChange={(v) => updateField("password_require_number", v)}
          />
          <Toggle
            label="Require Special Characters"
            checked={form.password_require_special ?? true}
            onChange={(v) => updateField("password_require_special", v)}
          />
        </Section>

        {/* Session Management */}
        <Section
          title="Session Management"
          description="Control session timeouts and concurrent session limits"
          icon={<Clock className="w-5 h-5" />}
        >
          <NumberInput
            label="Session Timeout (minutes)"
            value={form.session_timeout_minutes ?? 480}
            onChange={(v) => updateField("session_timeout_minutes", v)}
            min={15}
            max={10080}
            description="Inactive sessions will be automatically expired"
          />
          <NumberInput
            label="Max Concurrent Sessions"
            value={form.max_concurrent_sessions ?? 5}
            onChange={(v) => updateField("max_concurrent_sessions", v)}
            min={1}
            max={50}
            description="Maximum number of active sessions per user"
          />
        </Section>

        {/* API Access */}
        <Section
          title="API Access"
          description="Configure API rate limits and key management"
          icon={<Key className="w-5 h-5" />}
        >
          <NumberInput
            label="API Rate Limit (requests/minute)"
            value={form.api_rate_limit_per_minute ?? 60}
            onChange={(v) => updateField("api_rate_limit_per_minute", v)}
            min={10}
            max={10000}
          />
          <NumberInput
            label="Max API Keys per User"
            value={form.max_api_keys_per_user ?? 5}
            onChange={(v) => updateField("max_api_keys_per_user", v)}
            min={1}
            max={20}
          />
        </Section>

        {/* Data Protection */}
        <Section
          title="Data Protection"
          description="Encryption and data retention policies"
          icon={<Database className="w-5 h-5" />}
        >
          <div className="flex items-center gap-3 p-3 rounded-lg bg-green-50 border border-green-100 text-sm">
            <Lock className="w-4 h-4 text-green-600" />
            <span className="text-green-800">
              Encryption at rest (AES-256-GCM) and in transit (TLS 1.3) are always enabled
            </span>
          </div>
          <NumberInput
            label="Data Retention Period (days)"
            value={form.data_retention_days ?? 365}
            onChange={(v) => updateField("data_retention_days", v)}
            min={30}
            max={3650}
            description="Audit logs and analysis data older than this will be automatically purged"
          />
        </Section>

        {/* Breach Incidents */}
        <Section
          title="Security Incidents"
          description="Recent breach incidents and their current status"
          icon={<AlertTriangle className="w-5 h-5" />}
        >
          {incidents?.items && incidents.items.length > 0 ? (
            <div className="space-y-3">
              {incidents.items.slice(0, 5).map((incident) => (
                <div
                  key={incident.id}
                  className="flex items-center justify-between p-3 rounded-lg border border-[var(--border)] bg-[var(--bg-primary)]"
                >
                  <div className="flex items-center gap-3">
                    <span
                      className={`text-xs px-2 py-0.5 rounded-full font-medium ${severityColors[incident.severity]}`}
                    >
                      {incident.severity}
                    </span>
                    <div>
                      <p className="text-sm font-medium">{incident.title}</p>
                      <p className="text-xs text-[var(--text-secondary)]">
                        {new Date(incident.created_at).toLocaleDateString()} &middot; {incident.category}
                      </p>
                    </div>
                  </div>
                  <span
                    className={`text-xs px-2 py-0.5 rounded-full ${statusColors[incident.status]}`}
                  >
                    {incident.status}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-center py-8 text-[var(--text-secondary)]">
              <ShieldCheck className="w-8 h-8 mx-auto mb-2 text-green-500" />
              <p>No security incidents detected</p>
            </div>
          )}
        </Section>

        {/* Vendor Risk Assessment */}
        <Section
          title="Vendor Risk Assessment"
          description="Third-party vendor compliance and risk tracking"
          icon={<Network className="w-5 h-5" />}
        >
          {vendors && vendors.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-[var(--border)]">
                    <th className="text-left py-2 font-medium text-[var(--text-secondary)]">Vendor</th>
                    <th className="text-left py-2 font-medium text-[var(--text-secondary)]">Type</th>
                    <th className="text-left py-2 font-medium text-[var(--text-secondary)]">Risk</th>
                    <th className="text-left py-2 font-medium text-[var(--text-secondary)]">SOC 2</th>
                    <th className="text-left py-2 font-medium text-[var(--text-secondary)]">Status</th>
                    <th className="text-left py-2 font-medium text-[var(--text-secondary)]">Next Review</th>
                  </tr>
                </thead>
                <tbody>
                  {vendors.map((v) => (
                    <tr key={v.id} className="border-b border-[var(--border)]">
                      <td className="py-2 font-medium">{v.vendor_name}</td>
                      <td className="py-2 text-[var(--text-secondary)]">{v.vendor_type}</td>
                      <td className="py-2">
                        <span className={`text-xs px-2 py-0.5 rounded-full ${severityColors[v.risk_level]}`}>
                          {v.risk_level}
                        </span>
                      </td>
                      <td className="py-2">
                        {v.soc2_certified ? (
                          <CheckCircle2 className="w-4 h-4 text-green-500" />
                        ) : (
                          <span className="text-xs text-[var(--text-secondary)]">No</span>
                        )}
                      </td>
                      <td className="py-2">
                        <span className={`text-xs px-2 py-0.5 rounded-full ${vendorStatusColors[v.status]}`}>
                          {v.status.replace(/_/g, " ")}
                        </span>
                      </td>
                      <td className="py-2 text-xs text-[var(--text-secondary)]">
                        {v.next_review_at ? new Date(v.next_review_at).toLocaleDateString() : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="text-center py-8 text-[var(--text-secondary)]">
              <FileWarning className="w-8 h-8 mx-auto mb-2" />
              <p>No vendor assessments configured</p>
            </div>
          )}
        </Section>
      </div>
    </div>
  );
}
