"use client";

import { type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

interface StatsCardProps {
  icon: LucideIcon;
  label: string;
  value: string | number;
  trend?: {
    value: number;
    direction: "up" | "down";
  };
  className?: string;
}

export function StatsCard({
  icon: Icon,
  label,
  value,
  trend,
  className,
}: StatsCardProps) {
  return (
    <div
      className={cn(
        "rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6 animate-slide-up",
        className
      )}
    >
      <div className="flex items-center justify-between">
        <div className="rounded-lg bg-primary-50 p-2.5 dark:bg-primary-900/30">
          <Icon className="h-5 w-5 text-primary-600 dark:text-primary-400" />
        </div>
        {trend && (
          <span
            className={cn(
              "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium",
              trend.direction === "up"
                ? "bg-green-50 text-green-700 dark:bg-green-900/30 dark:text-green-400"
                : "bg-red-50 text-red-700 dark:bg-red-900/30 dark:text-red-400"
            )}
          >
            {trend.direction === "up" ? "\u2191" : "\u2193"}{" "}
            {Math.abs(trend.value)}%
          </span>
        )}
      </div>
      <div className="mt-4">
        <p className="text-sm font-medium text-[var(--dgr-text-secondary)]">
          {label}
        </p>
        <p className="mt-1 text-2xl font-bold text-[var(--dgr-text)]">
          {value}
        </p>
      </div>
    </div>
  );
}
