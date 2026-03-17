"use client";

import { useState, useCallback } from "react";
import {
  CreditCard,
  Loader2,
  AlertCircle,
  TrendingUp,
  Zap,
  HardDrive,
  Receipt,
  Download,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  Coins,
} from "lucide-react";
import { cn, formatDate } from "@/lib/utils";
import {
  useBillingOverview,
  usePurchaseCredits,
} from "@/lib/api/admin-console";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { EmptyState } from "@/components/shared/EmptyState";

export default function AdminBillingPage() {
  const { data: billing, isLoading } = useBillingOverview();
  const purchaseCredits = usePurchaseCredits();
  const [creditAmount, setCreditAmount] = useState(1000);
  const [showPurchaseForm, setShowPurchaseForm] = useState(false);

  const handlePurchase = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      if (creditAmount <= 0) return;
      purchaseCredits.mutate(
        { amount: creditAmount },
        { onSuccess: () => setShowPurchaseForm(false) }
      );
    },
    [creditAmount, purchaseCredits]
  );

  if (isLoading) {
    return <LoadingScreen fullPage={false} message="Loading billing..." />;
  }

  if (!billing) {
    return (
      <EmptyState
        icon={CreditCard}
        title="Billing not available"
        description="Unable to load billing information. Please try again later."
      />
    );
  }

  const creditsPercent =
    billing.aiCreditsLimit > 0
      ? (billing.aiCreditsBalance / billing.aiCreditsLimit) * 100
      : 0;

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-[var(--dgr-text)]">Billing</h1>
        <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
          Manage your subscription, credits, and invoices.
        </p>
      </div>

      {/* Plan + Credits cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {/* Plan */}
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-xs font-semibold text-[var(--dgr-text-secondary)]">
              Current Plan
            </h3>
            <span
              className={cn(
                "rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase",
                billing.plan.tier === "enterprise" &&
                  "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400",
                billing.plan.tier === "professional" &&
                  "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
                billing.plan.tier === "free" &&
                  "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400"
              )}
            >
              {billing.plan.tier}
            </span>
          </div>
          <p className="text-xl font-bold text-[var(--dgr-text)]">
            {billing.plan.name}
          </p>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            ${billing.plan.pricePerMonth.toLocaleString()}/month
          </p>
          <div className="mt-3 flex items-center gap-2 text-xs text-[var(--dgr-text-secondary)]">
            <span>
              {billing.currentSeats}/{billing.plan.maxSeats} seats
            </span>
            <span className="text-[var(--dgr-border)]">|</span>
            <span>
              Next billing: {formatDate(billing.nextBillingDate)}
            </span>
          </div>
          {billing.plan.tier !== "enterprise" && (
            <button className="mt-4 flex items-center gap-1 rounded-lg border border-primary-300 px-3 py-1.5 text-xs font-medium text-primary-700 hover:bg-primary-50 dark:border-primary-700 dark:text-primary-400 dark:hover:bg-primary-900/20">
              <ArrowUpRight className="h-3 w-3" />
              Upgrade Plan
            </button>
          )}
        </div>

        {/* AI Credits */}
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-xs font-semibold text-[var(--dgr-text-secondary)]">
              AI Credits
            </h3>
            <Zap className="h-4 w-4 text-amber-500" />
          </div>
          <p className="text-xl font-bold text-[var(--dgr-text)]">
            {billing.aiCreditsBalance.toLocaleString()}
          </p>
          <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
            of {billing.aiCreditsLimit.toLocaleString()} credits
          </p>
          <div className="mt-3 h-2 w-full rounded-full bg-surface-100 dark:bg-surface-800">
            <div
              className={cn(
                "h-2 rounded-full transition-all",
                creditsPercent > 50
                  ? "bg-green-500"
                  : creditsPercent > 20
                    ? "bg-yellow-500"
                    : "bg-red-500"
              )}
              style={{ width: `${Math.min(creditsPercent, 100)}%` }}
            />
          </div>
          <button
            onClick={() => setShowPurchaseForm(!showPurchaseForm)}
            className="mt-4 flex items-center gap-1 rounded-lg bg-accent-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-accent-700"
          >
            <Coins className="h-3 w-3" />
            Purchase Credits
          </button>
        </div>

        {/* Monthly spend */}
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-xs font-semibold text-[var(--dgr-text-secondary)]">
              Monthly Spend
            </h3>
            <TrendingUp className="h-4 w-4 text-primary-500" />
          </div>
          <p className="text-xl font-bold text-[var(--dgr-text)]">
            ${billing.monthlySpend.toLocaleString()}
          </p>
          <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
            Current billing period
          </p>
        </div>
      </div>

      {/* Purchase credits form */}
      {showPurchaseForm && (
        <div className="rounded-xl border border-accent-200 bg-accent-50/30 p-5 dark:border-accent-800 dark:bg-accent-900/10 animate-fade-in">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-3">
            Purchase AI Credits
          </h3>
          <form onSubmit={handlePurchase} className="flex items-end gap-3">
            <div className="flex-1 max-w-xs">
              <label className="mb-1 block text-xs font-medium text-[var(--dgr-text)]">
                Amount
              </label>
              <input
                type="number"
                min={100}
                step={100}
                value={creditAmount}
                onChange={(e) => setCreditAmount(parseInt(e.target.value) || 0)}
                className="w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              />
              <p className="mt-1 text-[10px] text-[var(--dgr-text-secondary)]">
                Estimated cost: ${(creditAmount * 0.01).toFixed(2)}
              </p>
            </div>
            <div className="flex gap-2">
              {[500, 1000, 5000, 10000].map((amount) => (
                <button
                  key={amount}
                  type="button"
                  onClick={() => setCreditAmount(amount)}
                  className={cn(
                    "rounded-lg border px-3 py-2 text-xs font-medium transition-colors",
                    creditAmount === amount
                      ? "border-accent-500 bg-accent-100 text-accent-700 dark:bg-accent-900/20 dark:text-accent-400"
                      : "border-[var(--dgr-border)] text-[var(--dgr-text-secondary)] hover:border-surface-300"
                  )}
                >
                  {amount.toLocaleString()}
                </button>
              ))}
            </div>
            <button
              type="submit"
              disabled={creditAmount <= 0 || purchaseCredits.isPending}
              className="flex items-center gap-1.5 rounded-lg bg-accent-600 px-5 py-2 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
            >
              {purchaseCredits.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <CreditCard className="h-4 w-4" />
              )}
              Purchase
            </button>
            <button
              type="button"
              onClick={() => setShowPurchaseForm(false)}
              className="rounded-lg px-3 py-2 text-sm font-medium text-[var(--dgr-text-secondary)] hover:text-[var(--dgr-text)]"
            >
              Cancel
            </button>
          </form>
          {purchaseCredits.isError && (
            <div className="mt-3 flex items-center gap-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-900/20 dark:text-red-400">
              <AlertCircle className="h-4 w-4 shrink-0" />
              Failed to purchase credits. Please try again.
            </div>
          )}
        </div>
      )}

      {/* Usage breakdown */}
      {billing.usageBreakdown.length > 0 && (
        <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
          <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
            <HardDrive className="inline h-4 w-4 mr-1.5" />
            Usage Breakdown
          </h3>
          <div className="space-y-3">
            {billing.usageBreakdown.map((item, idx) => {
              const maxCost = Math.max(
                ...billing.usageBreakdown.map((u) => u.cost)
              );
              const barWidth =
                maxCost > 0 ? (item.cost / maxCost) * 100 : 0;
              return (
                <div key={idx}>
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs font-medium text-[var(--dgr-text)]">
                      {item.category}
                    </span>
                    <div className="flex items-center gap-3 text-xs text-[var(--dgr-text-secondary)]">
                      <span>
                        {item.amount.toLocaleString()} {item.unit}
                      </span>
                      <span className="font-medium text-[var(--dgr-text)]">
                        ${item.cost.toFixed(2)}
                      </span>
                    </div>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-surface-100 dark:bg-surface-800">
                    <div
                      className="h-1.5 rounded-full bg-primary-500 transition-all"
                      style={{ width: `${barWidth}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Invoices */}
      <div className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5">
        <h3 className="text-sm font-semibold text-[var(--dgr-text)] mb-4">
          <Receipt className="inline h-4 w-4 mr-1.5" />
          Recent Invoices
        </h3>
        {billing.invoices.length === 0 ? (
          <p className="py-4 text-center text-xs text-[var(--dgr-text-secondary)]">
            No invoices yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--dgr-border)]">
                  <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                    Date
                  </th>
                  <th className="pb-2 pr-3 text-left font-medium text-[var(--dgr-text-secondary)]">
                    Description
                  </th>
                  <th className="pb-2 pr-3 text-right font-medium text-[var(--dgr-text-secondary)]">
                    Amount
                  </th>
                  <th className="pb-2 pr-3 text-center font-medium text-[var(--dgr-text-secondary)]">
                    Status
                  </th>
                  <th className="pb-2 text-right font-medium text-[var(--dgr-text-secondary)]">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody>
                {billing.invoices.map((invoice) => (
                  <tr
                    key={invoice.id}
                    className="border-b border-[var(--dgr-border)] last:border-0"
                  >
                    <td className="py-2.5 pr-3 text-[var(--dgr-text)]">
                      {formatDate(invoice.invoiceDate)}
                    </td>
                    <td className="py-2.5 pr-3 text-[var(--dgr-text)]">
                      {invoice.description}
                    </td>
                    <td className="py-2.5 pr-3 text-right font-medium text-[var(--dgr-text)]">
                      ${invoice.amount.toFixed(2)}{" "}
                      <span className="text-[var(--dgr-text-secondary)]">
                        {invoice.currency}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3 text-center">
                      <span
                        className={cn(
                          "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium",
                          invoice.status === "paid" &&
                            "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
                          invoice.status === "pending" &&
                            "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
                          invoice.status === "overdue" &&
                            "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
                          invoice.status === "void" &&
                            "bg-surface-100 text-surface-600 dark:bg-surface-800 dark:text-surface-400"
                        )}
                      >
                        {invoice.status === "paid" && (
                          <CheckCircle2 className="h-3 w-3" />
                        )}
                        {invoice.status === "pending" && (
                          <Clock className="h-3 w-3" />
                        )}
                        {invoice.status === "overdue" && (
                          <AlertCircle className="h-3 w-3" />
                        )}
                        {invoice.status}
                      </span>
                    </td>
                    <td className="py-2.5 text-right">
                      {invoice.pdfUrl && (
                        <a
                          href={invoice.pdfUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[10px] font-medium text-primary-600 hover:bg-primary-50 dark:text-primary-400 dark:hover:bg-primary-900/20"
                        >
                          <Download className="h-3 w-3" />
                          PDF
                        </a>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
