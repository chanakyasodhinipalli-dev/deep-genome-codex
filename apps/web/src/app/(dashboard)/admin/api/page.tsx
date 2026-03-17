"use client";

import { useState, useCallback } from "react";
import {
  Code2,
  Plus,
  Loader2,
  AlertCircle,
  Key,
  Copy,
  CheckCircle2,
  RotateCw,
  Trash2,
  Globe,
  Send,
  ChevronDown,
  ChevronRight,
  Clock,
  X,
  Webhook,
  XCircle,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  useAPIKeys,
  useCreateAPIKey,
  useRevokeAPIKey,
  useRotateAPIKey,
  useWebhooks,
  useCreateWebhook,
  useUpdateWebhook,
  useDeleteWebhook,
  useTestWebhook,
  useWebhookDeliveries,
  AVAILABLE_SCOPES,
  WEBHOOK_EVENTS,
  type WebhookEvent,
} from "@/lib/api/marketplace";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";

export default function AdminAPIPage() {
  return (
    <div className="space-y-8 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
          API & Webhooks
        </h1>
        <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
          Manage API keys and webhook integrations.
        </p>
      </div>

      <APIKeysSection />
      <WebhooksSection />
    </div>
  );
}

function APIKeysSection() {
  const { data: keys, isLoading } = useAPIKeys();
  const createKey = useCreateAPIKey();
  const revokeKey = useRevokeAPIKey();
  const rotateKey = useRotateAPIKey();

  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newKeyName, setNewKeyName] = useState("");
  const [newKeyScopes, setNewKeyScopes] = useState<string[]>([]);
  const [newKeyExpiry, setNewKeyExpiry] = useState(90);
  const [createdKey, setCreatedKey] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);

  const handleCreate = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      if (!newKeyName.trim() || newKeyScopes.length === 0) return;
      createKey.mutate(
        {
          name: newKeyName,
          scopes: newKeyScopes,
          expiresInDays: newKeyExpiry > 0 ? newKeyExpiry : undefined,
        },
        {
          onSuccess: (result) => {
            setCreatedKey(result.key);
            setShowCreateForm(false);
            setNewKeyName("");
            setNewKeyScopes([]);
          },
        }
      );
    },
    [newKeyName, newKeyScopes, newKeyExpiry, createKey]
  );

  const handleCopyKey = useCallback(() => {
    if (createdKey) {
      navigator.clipboard.writeText(createdKey);
      setCopiedKey(true);
      setTimeout(() => setCopiedKey(false), 2000);
    }
  }, [createdKey]);

  const toggleScope = useCallback((scope: string) => {
    setNewKeyScopes((prev) =>
      prev.includes(scope)
        ? prev.filter((s) => s !== scope)
        : [...prev, scope]
    );
  }, []);

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading API keys..." />;
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold text-[var(--dgr-text)]">
          <Key className="inline h-5 w-5 mr-1.5" />
          API Keys
        </h2>
        <button
          onClick={() => setShowCreateForm(!showCreateForm)}
          className="flex items-center gap-2 rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white hover:bg-primary-600"
        >
          <Plus className="h-4 w-4" />
          Create Key
        </button>
      </div>

      {/* Created key banner */}
      {createdKey && (
        <div className="rounded-xl border border-green-200 bg-green-50 p-4 dark:border-green-800 dark:bg-green-900/20 animate-fade-in">
          <div className="flex items-start gap-3">
            <CheckCircle2 className="h-5 w-5 shrink-0 text-green-500 mt-0.5" />
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-green-800 dark:text-green-300">
                API key created. Copy it now -- it will not be shown again.
              </p>
              <div className="mt-2 flex items-center gap-2">
                <code className="flex-1 rounded-lg bg-green-100 px-3 py-2 font-mono text-xs text-green-900 dark:bg-green-900/40 dark:text-green-200 break-all">
                  {createdKey}
                </code>
                <button
                  onClick={handleCopyKey}
                  className="shrink-0 rounded-lg border border-green-300 px-3 py-2 text-xs font-medium text-green-700 hover:bg-green-100 dark:border-green-700 dark:text-green-400 dark:hover:bg-green-900/30"
                >
                  {copiedKey ? (
                    <CheckCircle2 className="h-4 w-4" />
                  ) : (
                    <Copy className="h-4 w-4" />
                  )}
                </button>
              </div>
            </div>
            <button
              onClick={() => setCreatedKey(null)}
              className="shrink-0 text-green-500 hover:text-green-700"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      {/* Create form */}
      {showCreateForm && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5 space-y-4 animate-fade-in">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)]">
            Create API Key
          </h3>
          <form onSubmit={handleCreate} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                  Name
                </label>
                <input
                  type="text"
                  value={newKeyName}
                  onChange={(e) => setNewKeyName(e.target.value)}
                  required
                  placeholder="e.g., Production API Key"
                  className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                  Expires In (days, 0 = never)
                </label>
                <input
                  type="number"
                  min={0}
                  value={newKeyExpiry}
                  onChange={(e) =>
                    setNewKeyExpiry(parseInt(e.target.value) || 0)
                  }
                  className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                />
              </div>
            </div>
            <div>
              <label className="mb-2 block text-xs font-medium text-[var(--dgr-text)]">
                Scopes
              </label>
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {AVAILABLE_SCOPES.map(({ value, label }) => (
                  <label
                    key={value}
                    className="flex items-center gap-2 cursor-pointer"
                  >
                    <input
                      type="checkbox"
                      checked={newKeyScopes.includes(value)}
                      onChange={() => toggleScope(value)}
                      className="h-4 w-4 rounded border-[var(--dgr-border)] text-primary-600 focus:ring-primary-500"
                    />
                    <span className="text-xs text-[var(--dgr-text)]">
                      {label}
                    </span>
                  </label>
                ))}
              </div>
            </div>
            <div className="flex items-center gap-3">
              <button
                type="submit"
                disabled={
                  !newKeyName.trim() ||
                  newKeyScopes.length === 0 ||
                  createKey.isPending
                }
                className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
              >
                {createKey.isPending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Key className="h-4 w-4" />
                )}
                Create Key
              </button>
              <button
                type="button"
                onClick={() => setShowCreateForm(false)}
                className="rounded-lg px-4 py-2 text-sm font-medium text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
              >
                Cancel
              </button>
            </div>
            {createKey.isError && (
              <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
                <AlertCircle className="h-4 w-4 shrink-0" />
                Failed to create API key. Please try again.
              </div>
            )}
          </form>
        </div>
      )}

      {/* Keys table */}
      {!keys || keys.length === 0 ? (
        <EmptyState
          icon={Key}
          title="No API keys"
          description="Create an API key to access the Deep Genome Research API programmatically."
          className="py-10"
          action={{
            label: "Create Key",
            onClick: () => setShowCreateForm(true),
          }}
        />
      ) : (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--dgr-border)] bg-surface-50 dark:bg-surface-900/50">
                  <th className="px-4 py-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                    Name
                  </th>
                  <th className="px-4 py-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                    Key Prefix
                  </th>
                  <th className="px-4 py-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                    Scopes
                  </th>
                  <th className="px-4 py-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                    Last Used
                  </th>
                  <th className="px-4 py-3 text-center font-medium text-[var(--dgr-text-secondary)]">
                    Status
                  </th>
                  <th className="px-4 py-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody>
                {keys.map((apiKey) => (
                  <tr
                    key={apiKey.id}
                    className="border-b border-[var(--dgr-border)] last:border-0"
                  >
                    <td className="px-4 py-3 font-medium text-[var(--dgr-text)]">
                      {apiKey.name}
                    </td>
                    <td className="px-4 py-3">
                      <code className="rounded bg-surface-100 px-1.5 py-0.5 font-mono text-[10px] text-[var(--dgr-text)] dark:bg-surface-800">
                        {apiKey.prefix}...
                      </code>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        {apiKey.scopes.slice(0, 3).map((scope) => (
                          <span
                            key={scope}
                            className="rounded bg-primary-100 px-1.5 py-0.5 text-[10px] text-primary-700 dark:bg-primary-900/30 dark:text-primary-400"
                          >
                            {scope}
                          </span>
                        ))}
                        {apiKey.scopes.length > 3 && (
                          <span className="text-[10px] text-[var(--dgr-text-secondary)]">
                            +{apiKey.scopes.length - 3}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-[var(--dgr-text-secondary)]">
                      {apiKey.lastUsedAt
                        ? formatDate(apiKey.lastUsedAt)
                        : "Never"}
                    </td>
                    <td className="px-4 py-3 text-center">
                      <span
                        className={cn(
                          "rounded-full px-2 py-0.5 text-[10px] font-medium",
                          apiKey.status === "active" &&
                            "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
                          apiKey.status === "revoked" &&
                            "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
                          apiKey.status === "expired" &&
                            "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400"
                        )}
                      >
                        {apiKey.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      {apiKey.status === "active" && (
                        <div className="flex items-center justify-end gap-1">
                          <button
                            onClick={() => rotateKey.mutate(apiKey.id)}
                            disabled={rotateKey.isPending}
                            className="rounded p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 dark:hover:bg-surface-800"
                            title="Rotate key"
                          >
                            <RotateCw className="h-3.5 w-3.5" />
                          </button>
                          <button
                            onClick={() => revokeKey.mutate(apiKey.id)}
                            disabled={revokeKey.isPending}
                            className="rounded p-1.5 text-red-500 hover:bg-red-50 dark:hover:bg-red-900/20"
                            title="Revoke key"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      )}
                    </td>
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

function WebhooksSection() {
  const { data: webhooks, isLoading } = useWebhooks();
  const createWebhook = useCreateWebhook();
  const updateWebhook = useUpdateWebhook();
  const deleteWebhook = useDeleteWebhook();
  const testWebhook = useTestWebhook();

  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newUrl, setNewUrl] = useState("");
  const [newEvents, setNewEvents] = useState<WebhookEvent[]>([]);
  const [newDescription, setNewDescription] = useState("");
  const [expandedWebhookId, setExpandedWebhookId] = useState<string | null>(
    null
  );
  const [testResult, setTestResult] = useState<{
    webhookId: string;
    success: boolean;
    statusCode: number;
    responseTime: number;
  } | null>(null);

  const handleCreate = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      if (!newUrl.trim() || newEvents.length === 0) return;
      createWebhook.mutate(
        { url: newUrl, events: newEvents, description: newDescription },
        {
          onSuccess: () => {
            setShowCreateForm(false);
            setNewUrl("");
            setNewEvents([]);
            setNewDescription("");
          },
        }
      );
    },
    [newUrl, newEvents, newDescription, createWebhook]
  );

  const handleTest = useCallback(
    (id: string) => {
      testWebhook.mutate(id, {
        onSuccess: (result) =>
          setTestResult({ webhookId: id, ...result }),
      });
    },
    [testWebhook]
  );

  const toggleEvent = useCallback((event: WebhookEvent) => {
    setNewEvents((prev) =>
      prev.includes(event)
        ? prev.filter((e) => e !== event)
        : [...prev, event]
    );
  }, []);

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading webhooks..." />;
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold text-[var(--dgr-text)]">
          <Globe className="inline h-5 w-5 mr-1.5" />
          Webhooks
        </h2>
        <button
          onClick={() => setShowCreateForm(!showCreateForm)}
          className="flex items-center gap-2 rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white hover:bg-primary-600"
        >
          <Plus className="h-4 w-4" />
          Add Webhook
        </button>
      </div>

      {/* Create form */}
      {showCreateForm && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5 space-y-4 animate-fade-in">
          <form onSubmit={handleCreate} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                  Endpoint URL
                </label>
                <input
                  type="url"
                  value={newUrl}
                  onChange={(e) => setNewUrl(e.target.value)}
                  required
                  placeholder="https://example.com/webhooks/dgr"
                  className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                  Description
                </label>
                <input
                  type="text"
                  value={newDescription}
                  onChange={(e) => setNewDescription(e.target.value)}
                  placeholder="e.g., Slack notifications"
                  className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                />
              </div>
            </div>
            <div>
              <label className="mb-2 block text-xs font-medium text-[var(--dgr-text)]">
                Events
              </label>
              <div className="grid gap-2 sm:grid-cols-3">
                {WEBHOOK_EVENTS.map(({ value, label }) => (
                  <label
                    key={value}
                    className="flex items-center gap-2 cursor-pointer"
                  >
                    <input
                      type="checkbox"
                      checked={newEvents.includes(value)}
                      onChange={() => toggleEvent(value)}
                      className="h-4 w-4 rounded border-[var(--dgr-border)] text-primary-600 focus:ring-primary-500"
                    />
                    <span className="text-xs text-[var(--dgr-text)]">
                      {label}
                    </span>
                  </label>
                ))}
              </div>
            </div>
            <div className="flex items-center gap-3">
              <button
                type="submit"
                disabled={
                  !newUrl.trim() ||
                  newEvents.length === 0 ||
                  createWebhook.isPending
                }
                className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
              >
                {createWebhook.isPending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Webhook className="h-4 w-4" />
                )}
                Create Webhook
              </button>
              <button
                type="button"
                onClick={() => setShowCreateForm(false)}
                className="rounded-lg px-4 py-2 text-sm font-medium text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
              >
                Cancel
              </button>
            </div>
            {createWebhook.isError && (
              <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
                <AlertCircle className="h-4 w-4 shrink-0" />
                Failed to create webhook. Please try again.
              </div>
            )}
          </form>
        </div>
      )}

      {/* Webhooks list */}
      {!webhooks || webhooks.length === 0 ? (
        <EmptyState
          icon={Globe}
          title="No webhooks"
          description="Add a webhook to receive real-time notifications when events occur."
          className="py-10"
          action={{
            label: "Add Webhook",
            onClick: () => setShowCreateForm(true),
          }}
        />
      ) : (
        <div className="space-y-3">
          {webhooks.map((webhook) => (
            <div
              key={webhook.id}
              className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] overflow-hidden"
            >
              <div className="flex items-center justify-between p-4">
                <div className="flex items-center gap-3 min-w-0 flex-1">
                  <div
                    className={cn(
                      "h-2.5 w-2.5 rounded-full shrink-0",
                      webhook.isActive ? "bg-green-500" : "bg-surface-400"
                    )}
                  />
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-[var(--dgr-text)] truncate">
                      {webhook.url}
                    </p>
                    <p className="text-[10px] text-[var(--dgr-text-secondary)]">
                      {webhook.description || "No description"} |{" "}
                      {webhook.events.length} events
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  {testResult?.webhookId === webhook.id && (
                    <span
                      className={cn(
                        "mr-2 text-[10px] font-medium",
                        testResult.success
                          ? "text-green-600 dark:text-green-400"
                          : "text-red-600 dark:text-red-400"
                      )}
                    >
                      {testResult.success ? "OK" : "Failed"} (
                      {testResult.statusCode}) {testResult.responseTime}ms
                    </span>
                  )}
                  <button
                    onClick={() => handleTest(webhook.id)}
                    disabled={testWebhook.isPending}
                    className="rounded p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 dark:hover:bg-surface-800"
                    title="Test webhook"
                  >
                    <Send className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() =>
                      updateWebhook.mutate({
                        id: webhook.id,
                        isActive: !webhook.isActive,
                      })
                    }
                    className={cn(
                      "rounded px-2 py-1 text-[10px] font-medium",
                      webhook.isActive
                        ? "text-green-600 hover:bg-green-50 dark:text-green-400 dark:hover:bg-green-900/20"
                        : "text-surface-500 hover:bg-surface-100 dark:hover:bg-surface-800"
                    )}
                  >
                    {webhook.isActive ? "Active" : "Paused"}
                  </button>
                  <button
                    onClick={() =>
                      setExpandedWebhookId(
                        expandedWebhookId === webhook.id
                          ? null
                          : webhook.id
                      )
                    }
                    className="rounded p-1.5 text-[var(--dgr-text-secondary)] hover:bg-surface-100 dark:hover:bg-surface-800"
                  >
                    {expandedWebhookId === webhook.id ? (
                      <ChevronDown className="h-3.5 w-3.5" />
                    ) : (
                      <ChevronRight className="h-3.5 w-3.5" />
                    )}
                  </button>
                  <button
                    onClick={() => deleteWebhook.mutate(webhook.id)}
                    disabled={deleteWebhook.isPending}
                    className="rounded p-1.5 text-red-500 hover:bg-red-50 dark:hover:bg-red-900/20"
                    title="Delete webhook"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              {/* Delivery history */}
              {expandedWebhookId === webhook.id && (
                <WebhookDeliveryHistory webhookId={webhook.id} />
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function WebhookDeliveryHistory({ webhookId }: { webhookId: string }) {
  const { data: deliveries, isLoading } = useWebhookDeliveries(webhookId);

  return (
    <div className="border-t border-[var(--dgr-border)] p-4 animate-fade-in">
      <h4 className="text-xs font-semibold text-[var(--dgr-text)] mb-2">
        Recent Deliveries
      </h4>
      {isLoading ? (
        <div className="flex items-center justify-center py-4">
          <Loader2 className="h-4 w-4 animate-spin text-accent-500" />
        </div>
      ) : !deliveries || deliveries.length === 0 ? (
        <p className="py-3 text-center text-[10px] text-[var(--dgr-text-secondary)]">
          No deliveries yet.
        </p>
      ) : (
        <div className="space-y-1 max-h-[300px] overflow-y-auto scrollbar-thin">
          {deliveries.map((delivery) => (
            <div
              key={delivery.id}
              className="flex items-center justify-between rounded-lg px-3 py-2 text-[10px] hover:bg-surface-100 dark:hover:bg-surface-800"
            >
              <div className="flex items-center gap-2">
                {delivery.success ? (
                  <CheckCircle2 className="h-3 w-3 text-green-500" />
                ) : (
                  <XCircle className="h-3 w-3 text-red-500" />
                )}
                <span className="font-medium text-[var(--dgr-text)]">
                  {delivery.event}
                </span>
              </div>
              <div className="flex items-center gap-3 text-[var(--dgr-text-secondary)]">
                <span>
                  {delivery.responseStatus
                    ? `${delivery.responseStatus}`
                    : "No response"}
                </span>
                {delivery.duration !== null && (
                  <span>{delivery.duration}ms</span>
                )}
                <span>
                  <Clock className="inline h-2.5 w-2.5 mr-0.5" />
                  {formatDate(delivery.createdAt)}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
