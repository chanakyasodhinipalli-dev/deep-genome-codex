"use client";

import { useState } from "react";
import {
  Globe,
  Plus,
  Trash2,
  Shield,
  CheckCircle2,
  XCircle,
  ExternalLink,
  Settings2,
  Clock,
  Users,
} from "lucide-react";
import {
  useSSOConnections,
  useCreateSSOConnection,
  useDeleteSSOConnection,
  type SSOConnectionCreate,
  type SSOConnection,
} from "@/lib/api/admin";

function SSOCard({ conn, onDelete }: { conn: SSOConnection; onDelete: (id: string) => void }) {
  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-secondary)] p-5 hover:shadow-sm transition-shadow">
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-3">
          <div className={`p-2 rounded-lg ${conn.provider === "saml" ? "bg-blue-50" : "bg-purple-50"}`}>
            <Globe className={`w-5 h-5 ${conn.provider === "saml" ? "text-blue-600" : "text-purple-600"}`} />
          </div>
          <div>
            <h3 className="font-medium">{conn.display_name}</h3>
            <p className="text-sm text-[var(--text-secondary)] uppercase mt-0.5">
              {conn.provider}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {conn.is_active ? (
            <span className="flex items-center gap-1 text-xs text-green-600 bg-green-50 px-2 py-1 rounded-full">
              <CheckCircle2 className="w-3 h-3" /> Active
            </span>
          ) : (
            <span className="flex items-center gap-1 text-xs text-gray-500 bg-gray-50 px-2 py-1 rounded-full">
              <XCircle className="w-3 h-3" /> Inactive
            </span>
          )}
          <button
            onClick={() => onDelete(conn.id)}
            className="p-1.5 rounded hover:bg-red-50 text-[var(--text-secondary)] hover:text-red-600 transition-colors"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-3 gap-4 text-sm">
        <div>
          <p className="text-[var(--text-secondary)] flex items-center gap-1">
            <Shield className="w-3.5 h-3.5" /> Enforce SSO
          </p>
          <p className="mt-0.5 font-medium">{conn.enforce_sso ? "Yes" : "No"}</p>
        </div>
        <div>
          <p className="text-[var(--text-secondary)] flex items-center gap-1">
            <Users className="w-3.5 h-3.5" /> Auto Provision
          </p>
          <p className="mt-0.5 font-medium">{conn.auto_provision_users ? "Yes" : "No"}</p>
        </div>
        <div>
          <p className="text-[var(--text-secondary)] flex items-center gap-1">
            <Clock className="w-3.5 h-3.5" /> Last Used
          </p>
          <p className="mt-0.5 font-medium">
            {conn.last_used_at
              ? new Date(conn.last_used_at).toLocaleDateString()
              : "Never"}
          </p>
        </div>
      </div>

      {conn.issuer_url && (
        <div className="mt-3 text-xs text-[var(--text-secondary)] flex items-center gap-1 truncate">
          <ExternalLink className="w-3 h-3 shrink-0" />
          <span className="truncate">{conn.issuer_url}</span>
        </div>
      )}
    </div>
  );
}

function CreateSSOModal({
  onClose,
  onCreate,
}: {
  onClose: () => void;
  onCreate: (data: SSOConnectionCreate) => void;
}) {
  const [provider, setProvider] = useState<"oidc" | "saml">("oidc");
  const [displayName, setDisplayName] = useState("");
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const [discoveryEndpoint, setDiscoveryEndpoint] = useState("");
  const [issuerUrl, setIssuerUrl] = useState("");
  const [metadataUrl, setMetadataUrl] = useState("");
  const [defaultRole, setDefaultRole] = useState("member");
  const [enforceSSO, setEnforceSSO] = useState(false);
  const [autoProvision, setAutoProvision] = useState(true);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const data: SSOConnectionCreate = {
      provider,
      display_name: displayName,
      default_role: defaultRole,
      enforce_sso: enforceSSO,
      auto_provision_users: autoProvision,
    };

    if (provider === "oidc") {
      data.client_id = clientId;
      data.client_secret = clientSecret;
      data.discovery_endpoint = discoveryEndpoint;
    } else {
      data.issuer_url = issuerUrl;
      data.metadata_url = metadataUrl;
    }

    onCreate(data);
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-[var(--bg-primary)] rounded-xl shadow-xl w-full max-w-lg mx-4 max-h-[90vh] overflow-y-auto">
        <div className="p-6 border-b border-[var(--border)]">
          <h2 className="text-lg font-semibold flex items-center gap-2">
            <Globe className="w-5 h-5" />
            Add SSO Connection
          </h2>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {/* Provider Selection */}
          <div>
            <label className="block text-sm font-medium mb-2">Provider Type</label>
            <div className="flex gap-3">
              <button
                type="button"
                onClick={() => setProvider("oidc")}
                className={`flex-1 px-4 py-3 rounded-lg border text-sm font-medium transition-colors ${
                  provider === "oidc"
                    ? "border-purple-500 bg-purple-50 text-purple-700"
                    : "border-[var(--border)] hover:bg-[var(--bg-secondary)]"
                }`}
              >
                OpenID Connect (OIDC)
                <p className="text-xs font-normal mt-1 opacity-70">Okta, Azure AD, Google</p>
              </button>
              <button
                type="button"
                onClick={() => setProvider("saml")}
                className={`flex-1 px-4 py-3 rounded-lg border text-sm font-medium transition-colors ${
                  provider === "saml"
                    ? "border-blue-500 bg-blue-50 text-blue-700"
                    : "border-[var(--border)] hover:bg-[var(--bg-secondary)]"
                }`}
              >
                SAML 2.0
                <p className="text-xs font-normal mt-1 opacity-70">Enterprise IdPs</p>
              </button>
            </div>
          </div>

          {/* Display Name */}
          <div>
            <label className="block text-sm font-medium mb-1">Display Name</label>
            <input
              type="text"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="e.g., Company Okta, Azure AD Production"
              required
              className="w-full px-3 py-2 border border-[var(--border)] rounded-md bg-[var(--bg-primary)] text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/30"
            />
          </div>

          {/* OIDC-specific fields */}
          {provider === "oidc" && (
            <>
              <div>
                <label className="block text-sm font-medium mb-1">Discovery Endpoint</label>
                <input
                  type="url"
                  value={discoveryEndpoint}
                  onChange={(e) => setDiscoveryEndpoint(e.target.value)}
                  placeholder="https://your-domain.okta.com/.well-known/openid-configuration"
                  className="w-full px-3 py-2 border border-[var(--border)] rounded-md bg-[var(--bg-primary)] text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                />
                <p className="text-xs text-[var(--text-secondary)] mt-1">
                  Endpoints will be auto-discovered from this URL
                </p>
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Client ID</label>
                <input
                  type="text"
                  value={clientId}
                  onChange={(e) => setClientId(e.target.value)}
                  required
                  className="w-full px-3 py-2 border border-[var(--border)] rounded-md bg-[var(--bg-primary)] text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Client Secret</label>
                <input
                  type="password"
                  value={clientSecret}
                  onChange={(e) => setClientSecret(e.target.value)}
                  required
                  className="w-full px-3 py-2 border border-[var(--border)] rounded-md bg-[var(--bg-primary)] text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                />
                <p className="text-xs text-[var(--text-secondary)] mt-1">
                  Encrypted at rest with AES-256-GCM
                </p>
              </div>
            </>
          )}

          {/* SAML-specific fields */}
          {provider === "saml" && (
            <>
              <div>
                <label className="block text-sm font-medium mb-1">IdP SSO URL</label>
                <input
                  type="url"
                  value={issuerUrl}
                  onChange={(e) => setIssuerUrl(e.target.value)}
                  placeholder="https://idp.example.com/sso/saml"
                  required
                  className="w-full px-3 py-2 border border-[var(--border)] rounded-md bg-[var(--bg-primary)] text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Metadata URL</label>
                <input
                  type="url"
                  value={metadataUrl}
                  onChange={(e) => setMetadataUrl(e.target.value)}
                  placeholder="https://idp.example.com/metadata"
                  className="w-full px-3 py-2 border border-[var(--border)] rounded-md bg-[var(--bg-primary)] text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                />
              </div>
            </>
          )}

          {/* Common Settings */}
          <div>
            <label className="block text-sm font-medium mb-1">Default Role</label>
            <select
              value={defaultRole}
              onChange={(e) => setDefaultRole(e.target.value)}
              className="w-full px-3 py-2 border border-[var(--border)] rounded-md bg-[var(--bg-primary)] text-sm"
            >
              <option value="viewer">Viewer</option>
              <option value="member">Member</option>
              <option value="admin">Admin</option>
            </select>
          </div>

          <div className="flex items-center gap-6">
            <label className="flex items-center gap-2 text-sm cursor-pointer">
              <input
                type="checkbox"
                checked={autoProvision}
                onChange={(e) => setAutoProvision(e.target.checked)}
                className="rounded"
              />
              Auto-provision new users
            </label>
            <label className="flex items-center gap-2 text-sm cursor-pointer">
              <input
                type="checkbox"
                checked={enforceSSO}
                onChange={(e) => setEnforceSSO(e.target.checked)}
                className="rounded"
              />
              Enforce SSO (disable password login)
            </label>
          </div>

          <div className="flex justify-end gap-3 pt-4 border-t border-[var(--border)]">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm border border-[var(--border)] rounded-lg hover:bg-[var(--bg-secondary)]"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 text-sm bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
            >
              Create Connection
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function SSOConfigPage() {
  const [showCreate, setShowCreate] = useState(false);
  const { data: connections, isLoading } = useSSOConnections();
  const createMutation = useCreateSSOConnection();
  const deleteMutation = useDeleteSSOConnection();

  const handleCreate = (data: SSOConnectionCreate) => {
    createMutation.mutate(data, {
      onSuccess: () => setShowCreate(false),
    });
  };

  const handleDelete = (id: string) => {
    if (window.confirm("Are you sure you want to delete this SSO connection?")) {
      deleteMutation.mutate(id);
    }
  };

  return (
    <div className="p-6 max-w-[1200px] mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-semibold flex items-center gap-2">
            <Settings2 className="w-6 h-6" />
            Single Sign-On (SSO)
          </h1>
          <p className="text-[var(--text-secondary)] mt-1">
            Configure enterprise identity provider integrations for your organization
          </p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors text-sm"
        >
          <Plus className="w-4 h-4" />
          Add Connection
        </button>
      </div>

      {/* Info Banner */}
      <div className="mb-6 p-4 rounded-lg bg-blue-50 border border-blue-100">
        <div className="flex items-start gap-3">
          <Shield className="w-5 h-5 text-blue-600 mt-0.5" />
          <div className="text-sm">
            <p className="font-medium text-blue-800">Enterprise SSO</p>
            <p className="text-blue-700 mt-1">
              SSO allows your organization members to log in using their existing
              corporate identity provider. Supports SAML 2.0 (Okta, Azure AD, OneLogin)
              and OpenID Connect (Google Workspace, Auth0, Keycloak).
            </p>
          </div>
        </div>
      </div>

      {/* Connections List */}
      {isLoading ? (
        <div className="text-center py-12 text-[var(--text-secondary)]">
          Loading SSO connections...
        </div>
      ) : connections?.length === 0 ? (
        <div className="text-center py-16 border border-dashed border-[var(--border)] rounded-lg">
          <Globe className="w-12 h-12 mx-auto text-[var(--text-secondary)] mb-4" />
          <h3 className="font-medium text-lg">No SSO Connections</h3>
          <p className="text-[var(--text-secondary)] mt-1 max-w-md mx-auto">
            Configure your first identity provider to enable single sign-on for your
            organization members.
          </p>
          <button
            onClick={() => setShowCreate(true)}
            className="mt-4 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 text-sm"
          >
            Add SSO Connection
          </button>
        </div>
      ) : (
        <div className="grid gap-4">
          {connections?.map((conn) => (
            <SSOCard key={conn.id} conn={conn} onDelete={handleDelete} />
          ))}
        </div>
      )}

      {/* Create Modal */}
      {showCreate && (
        <CreateSSOModal onClose={() => setShowCreate(false)} onCreate={handleCreate} />
      )}
    </div>
  );
}
