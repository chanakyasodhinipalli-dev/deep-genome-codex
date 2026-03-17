"use client";

import { useState } from "react";
import {
  User,
  Building,
  Key,
  Bell,
  Copy,
  Eye,
  EyeOff,
  Plus,
  Trash2,
} from "lucide-react";
import { useUser } from "@/lib/api/auth";
import { cn } from "@/lib/utils";

type Section = "profile" | "organization" | "api-keys" | "notifications";

const sections: { id: Section; label: string; icon: typeof User }[] = [
  { id: "profile", label: "Profile", icon: User },
  { id: "organization", label: "Organization", icon: Building },
  { id: "api-keys", label: "API Keys", icon: Key },
  { id: "notifications", label: "Notifications", icon: Bell },
];

export default function SettingsPage() {
  const { data: user } = useUser();
  const [activeSection, setActiveSection] = useState<Section>("profile");
  const [showApiKey, setShowApiKey] = useState(false);

  const mockApiKeys = [
    {
      id: "1",
      name: "Production Key",
      prefix: "dgr_live_****7x9k",
      createdAt: "2025-12-01",
      lastUsed: "2026-03-15",
    },
    {
      id: "2",
      name: "Development Key",
      prefix: "dgr_test_****3m2p",
      createdAt: "2026-01-15",
      lastUsed: "2026-03-14",
    },
  ];

  return (
    <div className="animate-fade-in">
      <h1 className="text-2xl font-bold text-[var(--dgr-text)]">Settings</h1>
      <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
        Manage your account and workspace preferences.
      </p>

      <div className="mt-6 flex gap-8">
        {/* Section nav */}
        <div className="w-48 shrink-0 space-y-1">
          {sections.map((section) => (
            <button
              key={section.id}
              onClick={() => setActiveSection(section.id)}
              className={cn(
                "flex w-full items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                activeSection === section.id
                  ? "bg-primary-50 text-primary-700 dark:bg-primary-900/20 dark:text-primary-400"
                  : "text-[var(--dgr-text-secondary)] hover:bg-surface-100 hover:text-[var(--dgr-text)] dark:hover:bg-surface-800"
              )}
            >
              <section.icon className="h-4 w-4" />
              {section.label}
            </button>
          ))}
        </div>

        {/* Section content */}
        <div className="flex-1 max-w-2xl">
          {activeSection === "profile" && (
            <div className="space-y-6">
              <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6">
                <h2 className="text-base font-semibold text-[var(--dgr-text)]">
                  Profile Information
                </h2>
                <div className="mt-5 space-y-4">
                  <div className="flex items-center gap-4">
                    <div className="flex h-16 w-16 items-center justify-center rounded-full bg-primary-100 text-xl font-bold text-primary-700 dark:bg-primary-900 dark:text-primary-300">
                      {user?.name
                        ?.split(" ")
                        .map((n) => n[0])
                        .join("")
                        .toUpperCase()
                        .slice(0, 2) || "U"}
                    </div>
                    <button className="rounded-lg border border-[var(--dgr-border)] px-3 py-1.5 text-sm font-medium text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800">
                      Change avatar
                    </button>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-[var(--dgr-text)]">
                      Full Name
                    </label>
                    <input
                      type="text"
                      defaultValue={user?.name || ""}
                      className="mt-1 w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-[var(--dgr-text)]">
                      Email
                    </label>
                    <input
                      type="email"
                      defaultValue={user?.email || ""}
                      disabled
                      className="mt-1 w-full rounded-lg border border-[var(--dgr-border)] bg-surface-50 px-3 py-2 text-sm text-[var(--dgr-text-secondary)] dark:bg-surface-800"
                    />
                    <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                      Email is managed by your identity provider.
                    </p>
                  </div>
                  <div className="flex justify-end pt-2">
                    <button className="rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white hover:bg-primary-600">
                      Save Changes
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}

          {activeSection === "organization" && (
            <div className="space-y-6">
              <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6">
                <h2 className="text-base font-semibold text-[var(--dgr-text)]">
                  Organization
                </h2>
                <div className="mt-5 space-y-4">
                  <div>
                    <label className="block text-sm font-medium text-[var(--dgr-text)]">
                      Organization Name
                    </label>
                    <input
                      type="text"
                      defaultValue="AI.MeD Technologies"
                      className="mt-1 w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-[var(--dgr-text)]">
                      Plan
                    </label>
                    <div className="mt-1 flex items-center gap-3">
                      <span className="rounded-full bg-accent-100 px-3 py-1 text-sm font-medium text-accent-700 dark:bg-accent-900/30 dark:text-accent-400">
                        Pro
                      </span>
                      <a
                        href="#"
                        className="text-sm font-medium text-primary-600 hover:underline dark:text-primary-400"
                      >
                        Upgrade plan
                      </a>
                    </div>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-[var(--dgr-text)]">
                      Members
                    </label>
                    <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
                      5 members in your organization.{" "}
                      <a
                        href="#"
                        className="font-medium text-primary-600 hover:underline dark:text-primary-400"
                      >
                        Manage members
                      </a>
                    </p>
                  </div>
                  <div className="flex justify-end pt-2">
                    <button className="rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white hover:bg-primary-600">
                      Save Changes
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}

          {activeSection === "api-keys" && (
            <div className="space-y-6">
              <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-base font-semibold text-[var(--dgr-text)]">
                      API Keys
                    </h2>
                    <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
                      Manage API keys for programmatic access.
                    </p>
                  </div>
                  <button className="flex items-center gap-2 rounded-lg bg-primary-700 px-3 py-2 text-sm font-medium text-white hover:bg-primary-600">
                    <Plus className="h-4 w-4" />
                    Create Key
                  </button>
                </div>

                <div className="mt-5 divide-y divide-[var(--dgr-border)] rounded-lg border border-[var(--dgr-border)]">
                  {mockApiKeys.map((key) => (
                    <div
                      key={key.id}
                      className="flex items-center justify-between px-4 py-3"
                    >
                      <div>
                        <p className="text-sm font-medium text-[var(--dgr-text)]">
                          {key.name}
                        </p>
                        <div className="mt-1 flex items-center gap-2">
                          <code className="rounded bg-surface-100 px-2 py-0.5 font-mono text-xs text-[var(--dgr-text-secondary)] dark:bg-surface-800">
                            {showApiKey
                              ? key.prefix.replace("****", "abcd")
                              : key.prefix}
                          </code>
                          <button
                            onClick={() => setShowApiKey(!showApiKey)}
                            className="text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
                          >
                            {showApiKey ? (
                              <EyeOff className="h-3.5 w-3.5" />
                            ) : (
                              <Eye className="h-3.5 w-3.5" />
                            )}
                          </button>
                          <button className="text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]">
                            <Copy className="h-3.5 w-3.5" />
                          </button>
                        </div>
                        <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                          Created {key.createdAt} &middot; Last used{" "}
                          {key.lastUsed}
                        </p>
                      </div>
                      <button className="rounded-lg p-2 text-surface-400 transition-colors hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-900/20 dark:hover:text-red-400">
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {activeSection === "notifications" && (
            <div className="space-y-6">
              <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6">
                <h2 className="text-base font-semibold text-[var(--dgr-text)]">
                  Notification Preferences
                </h2>
                <div className="mt-5 space-y-4">
                  {[
                    {
                      label: "Analysis Complete",
                      description:
                        "Get notified when a sequence or structure analysis finishes",
                      defaultChecked: true,
                    },
                    {
                      label: "Dataset Processing",
                      description:
                        "Get notified when an uploaded dataset finishes processing",
                      defaultChecked: true,
                    },
                    {
                      label: "Report Generated",
                      description:
                        "Get notified when a research report is ready",
                      defaultChecked: true,
                    },
                    {
                      label: "Team Activity",
                      description:
                        "Get notified when team members share results or update projects",
                      defaultChecked: false,
                    },
                    {
                      label: "Product Updates",
                      description:
                        "Receive updates about new features and improvements",
                      defaultChecked: false,
                    },
                  ].map((pref) => (
                    <div
                      key={pref.label}
                      className="flex items-center justify-between"
                    >
                      <div>
                        <p className="text-sm font-medium text-[var(--dgr-text)]">
                          {pref.label}
                        </p>
                        <p className="text-xs text-[var(--dgr-text-secondary)]">
                          {pref.description}
                        </p>
                      </div>
                      <label className="relative inline-flex cursor-pointer items-center">
                        <input
                          type="checkbox"
                          defaultChecked={pref.defaultChecked}
                          className="peer sr-only"
                        />
                        <div className="h-6 w-11 rounded-full bg-surface-300 after:absolute after:left-[2px] after:top-[2px] after:h-5 after:w-5 after:rounded-full after:bg-white after:transition-all after:content-[''] peer-checked:bg-accent-500 peer-checked:after:translate-x-full peer-focus:ring-2 peer-focus:ring-accent-300 dark:bg-surface-600" />
                      </label>
                    </div>
                  ))}
                  <div className="flex justify-end pt-2">
                    <button className="rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white hover:bg-primary-600">
                      Save Preferences
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
