"use client";

import { cn } from "@/lib/utils";

interface LoadingScreenProps {
  message?: string;
  className?: string;
  fullPage?: boolean;
}

export function LoadingScreen({
  message = "Loading...",
  className,
  fullPage = true,
}: LoadingScreenProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-4",
        fullPage && "fixed inset-0 z-50 bg-[var(--dgr-bg)]",
        !fullPage && "py-16",
        className
      )}
    >
      <div className="relative h-10 w-10">
        <div className="absolute inset-0 rounded-full border-2 border-surface-200 dark:border-surface-700" />
        <div className="absolute inset-0 animate-spinner rounded-full border-2 border-transparent border-t-accent-500" />
      </div>
      <p className="text-sm font-medium text-[var(--dgr-text-secondary)]">
        {message}
      </p>
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return (
    <div className={cn("relative h-5 w-5", className)}>
      <div className="absolute inset-0 rounded-full border-2 border-surface-200 dark:border-surface-700" />
      <div className="absolute inset-0 animate-spinner rounded-full border-2 border-transparent border-t-accent-500" />
    </div>
  );
}
