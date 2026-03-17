"use client";

import { useRouter } from "next/navigation";
import {
  Activity,
  Database,
  FolderOpen,
  Users,
  Plus,
  Upload,
  MessageSquare,
  FileBarChart,
  Dna,
  Clock,
} from "lucide-react";
import { StatsCard } from "@/components/shared/StatsCard";
import { useUser } from "@/lib/api/auth";
import { useAppStore } from "@/lib/stores/app-store";
import { cn, formatDate } from "@/lib/utils";

const mockStats = {
  activeAnalyses: 12,
  datasets: 47,
  projects: 8,
  teamMembers: 5,
};

const mockRecentActivity = [
  {
    id: "1",
    type: "analysis" as const,
    title: "BLAST search completed",
    description: "BRCA1 protein sequence against nr database",
    timestamp: new Date(Date.now() - 1000 * 60 * 23).toISOString(),
  },
  {
    id: "2",
    type: "dataset" as const,
    title: "Dataset uploaded",
    description: "whole_exome_variants.vcf (1.2 GB)",
    timestamp: new Date(Date.now() - 1000 * 60 * 60 * 2).toISOString(),
  },
  {
    id: "3",
    type: "report" as const,
    title: "Report generated",
    description: "Variant Effect Prediction Report - Patient Cohort A",
    timestamp: new Date(Date.now() - 1000 * 60 * 60 * 5).toISOString(),
  },
  {
    id: "4",
    type: "analysis" as const,
    title: "Structure prediction completed",
    description: "TP53 mutant (R273H) structure via Boltz-2",
    timestamp: new Date(Date.now() - 1000 * 60 * 60 * 8).toISOString(),
  },
  {
    id: "5",
    type: "dataset" as const,
    title: "Dataset processing complete",
    description: "rnaseq_counts_matrix.csv is ready for analysis",
    timestamp: new Date(Date.now() - 1000 * 60 * 60 * 24).toISOString(),
  },
];

const activityIcons = {
  analysis: Activity,
  dataset: Database,
  report: FileBarChart,
};

const activityColors = {
  analysis:
    "bg-blue-100 text-blue-600 dark:bg-blue-900/30 dark:text-blue-400",
  dataset:
    "bg-green-100 text-green-600 dark:bg-green-900/30 dark:text-green-400",
  report:
    "bg-purple-100 text-purple-600 dark:bg-purple-900/30 dark:text-purple-400",
};

export default function DashboardPage() {
  const router = useRouter();
  const { data: user } = useUser();
  const { toggleChatPanel } = useAppStore();

  const firstName = user?.name?.split(" ")[0] || "Researcher";

  const quickActions = [
    {
      icon: Plus,
      label: "New Analysis",
      description: "Start a new sequence or structure analysis",
      color:
        "bg-primary-50 text-primary-700 dark:bg-primary-900/20 dark:text-primary-400",
      onClick: () => router.push("/sequence"),
    },
    {
      icon: Upload,
      label: "Upload Dataset",
      description: "Upload FASTA, VCF, or other genomic files",
      color:
        "bg-green-50 text-green-700 dark:bg-green-900/20 dark:text-green-400",
      onClick: () => router.push("/datasets"),
    },
    {
      icon: MessageSquare,
      label: "Ask AI Assistant",
      description: "Chat with the RAG-powered research assistant",
      color:
        "bg-accent-50 text-accent-700 dark:bg-accent-900/20 dark:text-accent-400",
      onClick: toggleChatPanel,
    },
    {
      icon: FileBarChart,
      label: "View Reports",
      description: "Browse generated analysis reports",
      color:
        "bg-purple-50 text-purple-700 dark:bg-purple-900/20 dark:text-purple-400",
      onClick: () => router.push("/reports"),
    },
  ];

  return (
    <div className="space-y-8 animate-fade-in">
      {/* Welcome */}
      <div>
        <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
          Welcome back, {firstName}
        </h1>
        <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
          Here is an overview of your research workspace.
        </p>
      </div>

      {/* Stats */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatsCard
          icon={Activity}
          label="Active Analyses"
          value={mockStats.activeAnalyses}
          trend={{ value: 15, direction: "up" }}
        />
        <StatsCard
          icon={Database}
          label="Datasets"
          value={mockStats.datasets}
          trend={{ value: 8, direction: "up" }}
        />
        <StatsCard
          icon={FolderOpen}
          label="Projects"
          value={mockStats.projects}
        />
        <StatsCard
          icon={Users}
          label="Team Members"
          value={mockStats.teamMembers}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Recent Activity */}
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]">
          <div className="flex items-center justify-between border-b border-[var(--dgr-border)] px-5 py-4">
            <div className="flex items-center gap-2">
              <Clock className="h-4 w-4 text-[var(--dgr-text-secondary)]" />
              <h2 className="text-sm font-semibold text-[var(--dgr-text)]">
                Recent Activity
              </h2>
            </div>
          </div>
          <div className="divide-y divide-[var(--dgr-border)]">
            {mockRecentActivity.map((activity) => {
              const Icon = activityIcons[activity.type];
              return (
                <div
                  key={activity.id}
                  className="flex items-start gap-3 px-5 py-3.5 transition-colors hover:bg-surface-50 dark:hover:bg-surface-800/50"
                >
                  <div
                    className={cn(
                      "mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg",
                      activityColors[activity.type]
                    )}
                  >
                    <Icon className="h-4 w-4" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-[var(--dgr-text)]">
                      {activity.title}
                    </p>
                    <p className="mt-0.5 text-xs text-[var(--dgr-text-secondary)] truncate">
                      {activity.description}
                    </p>
                  </div>
                  <span className="shrink-0 text-xs text-[var(--dgr-text-secondary)]">
                    {formatDate(activity.timestamp)}
                  </span>
                </div>
              );
            })}
          </div>
        </div>

        {/* Quick Actions */}
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]">
          <div className="flex items-center gap-2 border-b border-[var(--dgr-border)] px-5 py-4">
            <Dna className="h-4 w-4 text-[var(--dgr-text-secondary)]" />
            <h2 className="text-sm font-semibold text-[var(--dgr-text)]">
              Quick Actions
            </h2>
          </div>
          <div className="grid grid-cols-2 gap-3 p-5">
            {quickActions.map((action) => (
              <button
                key={action.label}
                onClick={action.onClick}
                className="flex flex-col items-start rounded-xl border border-[var(--dgr-border)] p-4 text-left transition-all hover:border-primary-300 hover:shadow-sm dark:hover:border-primary-700"
              >
                <div
                  className={cn(
                    "flex h-10 w-10 items-center justify-center rounded-lg",
                    action.color
                  )}
                >
                  <action.icon className="h-5 w-5" />
                </div>
                <p className="mt-3 text-sm font-semibold text-[var(--dgr-text)]">
                  {action.label}
                </p>
                <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                  {action.description}
                </p>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
