"use client";

import { useMemo } from "react";
import {
  Users,
  TrendingUp,
  CreditCard,
  Activity,
  Loader2,
  AlertCircle,
  BarChart3,
} from "lucide-react";
import { cn } from "@/lib/utils";
import {
  usePLGOverview,
  useFunnelMetrics,
  useCohortData,
  useActivationMetrics,
} from "@/lib/api/analytics";
import { LoadingScreen } from "@/components/shared/LoadingScreen";

const FUNNEL_COLORS = [
  "bg-primary-600",
  "bg-primary-500",
  "bg-blue-500",
  "bg-blue-400",
  "bg-cyan-500",
  "bg-cyan-400",
];

function formatCurrency(value: number): string {
  if (value >= 1_000_000) return `$${(value / 1_000_000).toFixed(1)}M`;
  if (value >= 1_000) return `$${(value / 1_000).toFixed(1)}K`;
  return `$${value.toFixed(0)}`;
}

function formatNumber(value: number): string {
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)}K`;
  return value.toLocaleString();
}

function getRetentionColor(pct: number): string {
  if (pct >= 80) return "bg-green-600 text-white";
  if (pct >= 60) return "bg-green-500 text-white";
  if (pct >= 40) return "bg-yellow-500 text-white";
  if (pct >= 20) return "bg-orange-500 text-white";
  return "bg-red-500 text-white";
}

export default function AdminAnalyticsPage() {
  const {
    data: overview,
    isLoading: overviewLoading,
    isError: overviewError,
  } = usePLGOverview();
  const { data: funnel, isLoading: funnelLoading } = useFunnelMetrics();
  const { data: cohorts, isLoading: cohortsLoading } = useCohortData();
  const { data: activation, isLoading: activationLoading } =
    useActivationMetrics();

  const isLoading =
    overviewLoading || funnelLoading || cohortsLoading || activationLoading;

  const cohortWeeks = useMemo(() => {
    if (!cohorts?.cohorts.length) return [];
    const first = cohorts.cohorts[0];
    return Object.keys(first.retention).sort();
  }, [cohorts]);

  const maxFunnelCount = useMemo(() => {
    if (!funnel?.stages.length) return 1;
    return Math.max(...funnel.stages.map((s) => s.count), 1);
  }, [funnel]);

  const sourceBreakdown = useMemo(() => {
    if (!overview?.topActivationEvents.length) return [];
    return overview.topActivationEvents.map((event, i) => ({
      name: event,
      color: [
        "bg-primary-500",
        "bg-blue-500",
        "bg-cyan-500",
        "bg-green-500",
        "bg-yellow-500",
        "bg-purple-500",
        "bg-pink-500",
      ][i % 7],
    }));
  }, [overview]);

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading analytics..." />;
  }

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-[var(--dgr-text)]">
          PLG Analytics
        </h1>
        <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
          Product-led growth metrics, funnels, cohorts, and activation
          milestones.
        </p>
      </div>

      {/* Error state */}
      {overviewError && (
        <div className="flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
          <AlertCircle className="h-4 w-4 shrink-0" />
          Failed to load analytics data. Please try again.
        </div>
      )}

      {/* Top metrics row */}
      {overview && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <MetricCard
            icon={Users}
            iconColor="bg-primary-100 dark:bg-primary-900/30"
            iconTextColor="text-primary-700 dark:text-primary-400"
            label="Total Signups"
            value={formatNumber(overview.totalSignups)}
          />
          <MetricCard
            icon={Activity}
            iconColor="bg-green-100 dark:bg-green-900/30"
            iconTextColor="text-green-700 dark:text-green-400"
            label="Active Users (30d)"
            value={formatNumber(overview.activeUsers30d)}
          />
          <MetricCard
            icon={TrendingUp}
            iconColor="bg-blue-100 dark:bg-blue-900/30"
            iconTextColor="text-blue-700 dark:text-blue-400"
            label="Paid Conversion Rate"
            value={`${overview.paidConversionRate.toFixed(1)}%`}
          />
          <MetricCard
            icon={CreditCard}
            iconColor="bg-purple-100 dark:bg-purple-900/30"
            iconTextColor="text-purple-700 dark:text-purple-400"
            label="MRR"
            value={formatCurrency(overview.mrr)}
            annotation={`ARR ${formatCurrency(overview.arr)}`}
          />
        </div>
      )}

      {/* Conversion Funnel */}
      {funnel && funnel.stages.length > 0 && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-semibold text-[var(--dgr-text)]">
              Conversion Funnel
            </h2>
            <div className="text-sm text-[var(--dgr-text-secondary)]">
              Overall:{" "}
              <span className="font-medium text-[var(--dgr-text)]">
                {funnel.overallConversionRate.toFixed(1)}%
              </span>
            </div>
          </div>
          <div className="space-y-3">
            {funnel.stages.map((stage, idx) => {
              const widthPct = Math.max(
                (stage.count / maxFunnelCount) * 100,
                4
              );
              return (
                <div key={stage.stageName} className="flex items-center gap-4">
                  <div className="w-32 text-right">
                    <p className="text-sm font-medium text-[var(--dgr-text)]">
                      {stage.stageName}
                    </p>
                  </div>
                  <div className="flex-1">
                    <div className="flex items-center gap-3">
                      <div className="flex-1 h-8 rounded-lg bg-surface-100 dark:bg-surface-800 overflow-hidden">
                        <div
                          className={cn(
                            "h-full rounded-lg flex items-center px-3 transition-all duration-500",
                            FUNNEL_COLORS[idx % FUNNEL_COLORS.length]
                          )}
                          style={{ width: `${widthPct}%` }}
                        >
                          <span className="text-xs font-medium text-white whitespace-nowrap">
                            {formatNumber(stage.count)}
                          </span>
                        </div>
                      </div>
                      <div className="w-20 text-right">
                        <span className="text-sm font-medium text-[var(--dgr-text)]">
                          {stage.conversionRate.toFixed(1)}%
                        </span>
                      </div>
                    </div>
                    {stage.avgTimeToNextHours !== undefined &&
                      stage.avgTimeToNextHours > 0 && (
                        <p className="text-xs text-[var(--dgr-text-secondary)] mt-0.5 ml-1">
                          Avg{" "}
                          {stage.avgTimeToNextHours < 24
                            ? `${stage.avgTimeToNextHours.toFixed(0)}h`
                            : `${(stage.avgTimeToNextHours / 24).toFixed(1)}d`}{" "}
                          to next stage
                        </p>
                      )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Cohort Retention Heatmap */}
      {cohorts && cohorts.cohorts.length > 0 && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6">
          <h2 className="text-lg font-semibold text-[var(--dgr-text)] mb-4">
            Cohort Retention Heatmap
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr>
                  <th className="px-3 py-2 text-left font-medium text-[var(--dgr-text-secondary)] sticky left-0 bg-[var(--dgr-bg-secondary)]">
                    Cohort
                  </th>
                  <th className="px-3 py-2 text-center font-medium text-[var(--dgr-text-secondary)]">
                    Signups
                  </th>
                  {cohortWeeks.map((week) => (
                    <th
                      key={week}
                      className="px-3 py-2 text-center font-medium text-[var(--dgr-text-secondary)]"
                    >
                      {week}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {cohorts.cohorts.map((row) => (
                  <tr key={row.cohortWeek}>
                    <td className="px-3 py-2 font-medium text-[var(--dgr-text)] whitespace-nowrap sticky left-0 bg-[var(--dgr-bg-secondary)]">
                      {row.cohortWeek}
                    </td>
                    <td className="px-3 py-2 text-center text-[var(--dgr-text)]">
                      {row.signupCount}
                    </td>
                    {cohortWeeks.map((week) => {
                      const pct = row.retention[week];
                      if (pct === undefined) {
                        return (
                          <td
                            key={week}
                            className="px-3 py-2 text-center text-[var(--dgr-text-secondary)]"
                          >
                            --
                          </td>
                        );
                      }
                      return (
                        <td key={week} className="px-1 py-1">
                          <div
                            className={cn(
                              "rounded px-2 py-1.5 text-center font-medium",
                              getRetentionColor(pct)
                            )}
                          >
                            {pct.toFixed(0)}%
                          </div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-end gap-2 mt-3">
            <span className="text-xs text-[var(--dgr-text-secondary)]">
              Retention:
            </span>
            <span className="inline-block w-5 h-3 rounded bg-red-500" />
            <span className="text-xs text-[var(--dgr-text-secondary)]">
              Low
            </span>
            <span className="inline-block w-5 h-3 rounded bg-orange-500" />
            <span className="inline-block w-5 h-3 rounded bg-yellow-500" />
            <span className="inline-block w-5 h-3 rounded bg-green-500" />
            <span className="inline-block w-5 h-3 rounded bg-green-600" />
            <span className="text-xs text-[var(--dgr-text-secondary)]">
              High
            </span>
          </div>
        </div>
      )}

      {/* Activation Milestones */}
      {activation && activation.metrics.length > 0 && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-semibold text-[var(--dgr-text)]">
              Activation Milestones
            </h2>
            <span className="text-sm text-[var(--dgr-text-secondary)]">
              Total signups: {formatNumber(activation.totalSignups)}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--dgr-border)]">
                  <th className="px-4 py-3 text-left text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Milestone
                  </th>
                  <th className="px-4 py-3 text-right text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Users Reached
                  </th>
                  <th className="px-4 py-3 text-right text-xs font-medium text-[var(--dgr-text-secondary)]">
                    % of Signups
                  </th>
                  <th className="px-4 py-3 text-right text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Avg Days to Reach
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-[var(--dgr-text-secondary)]">
                    Progress
                  </th>
                </tr>
              </thead>
              <tbody>
                {activation.metrics.map((m) => (
                  <tr
                    key={m.milestoneName}
                    className="border-b border-[var(--dgr-border)] last:border-0"
                  >
                    <td className="px-4 py-3 font-medium text-[var(--dgr-text)]">
                      {m.milestoneName}
                    </td>
                    <td className="px-4 py-3 text-right text-[var(--dgr-text)]">
                      {formatNumber(m.totalReached)}
                    </td>
                    <td className="px-4 py-3 text-right text-[var(--dgr-text)]">
                      {m.percentOfSignups.toFixed(1)}%
                    </td>
                    <td className="px-4 py-3 text-right text-[var(--dgr-text)]">
                      {m.avgDaysToReach.toFixed(1)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="w-full max-w-[160px] h-2 rounded-full bg-surface-100 dark:bg-surface-800 overflow-hidden">
                        <div
                          className="h-full rounded-full bg-primary-500 transition-all duration-500"
                          style={{
                            width: `${Math.min(m.percentOfSignups, 100)}%`,
                          }}
                        />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Top Activation Events / Source breakdown */}
      {overview && overview.topActivationEvents.length > 0 && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6">
          <h2 className="text-lg font-semibold text-[var(--dgr-text)] mb-4">
            Top Activation Events
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {sourceBreakdown.map((source, idx) => (
              <div
                key={source.name}
                className="flex items-center gap-3 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3"
              >
                <div
                  className={cn("w-3 h-3 rounded-full shrink-0", source.color)}
                />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-[var(--dgr-text)] truncate">
                    {source.name}
                  </p>
                </div>
                <span className="text-xs font-medium text-[var(--dgr-text-secondary)]">
                  #{idx + 1}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Additional stats */}
      {overview && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4">
            <p className="text-xs text-[var(--dgr-text-secondary)]">
              Monthly Churn Rate
            </p>
            <p className="text-2xl font-bold text-[var(--dgr-text)]">
              {overview.churnRateMonthly.toFixed(2)}%
            </p>
          </div>
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4">
            <p className="text-xs text-[var(--dgr-text-secondary)]">
              Avg Credits per User
            </p>
            <p className="text-2xl font-bold text-[var(--dgr-text)]">
              {formatNumber(overview.avgCreditsPerUser)}
            </p>
          </div>
          <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4">
            <p className="text-xs text-[var(--dgr-text-secondary)]">
              Annual Recurring Revenue
            </p>
            <p className="text-2xl font-bold text-[var(--dgr-text)]">
              {formatCurrency(overview.arr)}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

function MetricCard({
  icon: Icon,
  iconColor,
  iconTextColor,
  label,
  value,
  annotation,
}: {
  icon: React.ComponentType<{ className?: string }>;
  iconColor: string;
  iconTextColor: string;
  label: string;
  value: string;
  annotation?: string;
}) {
  return (
    <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-4">
      <div className="flex items-center gap-3">
        <div className={cn("rounded-lg p-2", iconColor)}>
          <Icon className={cn("h-5 w-5", iconTextColor)} />
        </div>
        <div>
          <p className="text-xs text-[var(--dgr-text-secondary)]">{label}</p>
          <p className="text-xl font-bold text-[var(--dgr-text)]">{value}</p>
          {annotation && (
            <p className="text-xs text-[var(--dgr-text-secondary)]">
              {annotation}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
