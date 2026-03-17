"use client";

import { type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  action?: {
    label: string;
    onClick: () => void;
  };
  className?: string;
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  className,
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center py-16 px-4 text-center animate-fade-in",
        className
      )}
    >
      <div className="rounded-2xl bg-surface-100 p-4 dark:bg-surface-800">
        <Icon className="h-10 w-10 text-surface-400" />
      </div>
      <h3 className="mt-4 text-lg font-semibold text-[var(--dgr-text)]">
        {title}
      </h3>
      <p className="mt-2 max-w-sm text-sm text-[var(--dgr-text-secondary)]">
        {description}
      </p>
      {action && (
        <button
          onClick={action.onClick}
          className="mt-6 rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-primary-600"
        >
          {action.label}
        </button>
      )}
    </div>
  );
}
