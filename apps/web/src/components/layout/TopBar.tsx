"use client";

import { useState, useRef, useEffect } from "react";
import { usePathname } from "next/navigation";
import {
  Search,
  Bell,
  ChevronDown,
  User,
  Settings,
  LogOut,
  ChevronRight,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useUser } from "@/lib/api/auth";

const pathLabels: Record<string, string> = {
  "": "Dashboard",
  projects: "Projects",
  datasets: "Datasets",
  sequence: "Sequence Analysis",
  structures: "Structures",
  pathways: "Pathways",
  reports: "Reports",
  settings: "Settings",
};

export function TopBar() {
  const pathname = usePathname();
  const { data: user } = useUser();
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  const segments = pathname.split("/").filter(Boolean);
  const breadcrumbs = segments.length === 0 ? [""] : segments;

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setDropdownOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-6">
      <div className="flex items-center gap-1.5 text-sm">
        {breadcrumbs.map((segment, i) => (
          <span key={i} className="flex items-center gap-1.5">
            {i > 0 && (
              <ChevronRight className="h-3.5 w-3.5 text-[var(--dgr-text-secondary)]" />
            )}
            <span
              className={cn(
                i === breadcrumbs.length - 1
                  ? "font-medium text-[var(--dgr-text)]"
                  : "text-[var(--dgr-text-secondary)]"
              )}
            >
              {pathLabels[segment] || segment}
            </span>
          </span>
        ))}
      </div>

      <div className="flex items-center gap-4">
        <div className="relative hidden sm:block">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--dgr-text-secondary)]" />
          <input
            type="text"
            placeholder="Search..."
            className="h-9 w-64 rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] pl-9 pr-14 text-sm text-[var(--dgr-text)] placeholder:text-[var(--dgr-text-secondary)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
          />
          <kbd className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 rounded border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--dgr-text-secondary)]">
            {"\u2318"}K
          </kbd>
        </div>

        <button className="relative rounded-lg p-2 text-[var(--dgr-text-secondary)] transition-colors hover:bg-surface-100 hover:text-[var(--dgr-text)] dark:hover:bg-surface-800">
          <Bell className="h-5 w-5" />
          <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-red-500" />
        </button>

        <div ref={dropdownRef} className="relative">
          <button
            onClick={() => setDropdownOpen(!dropdownOpen)}
            className="flex items-center gap-2 rounded-lg p-1.5 transition-colors hover:bg-surface-100 dark:hover:bg-surface-800"
          >
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-primary-100 text-sm font-medium text-primary-700 dark:bg-primary-900 dark:text-primary-300">
              {user?.name
                ? user.name
                    .split(" ")
                    .map((n) => n[0])
                    .join("")
                    .toUpperCase()
                    .slice(0, 2)
                : "U"}
            </div>
            <ChevronDown className="h-4 w-4 text-[var(--dgr-text-secondary)]" />
          </button>

          {dropdownOpen && (
            <div className="absolute right-0 top-full mt-2 w-56 rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] py-1 shadow-lg animate-slide-up">
              {user && (
                <div className="border-b border-[var(--dgr-border)] px-4 py-3">
                  <p className="text-sm font-medium text-[var(--dgr-text)]">
                    {user.name}
                  </p>
                  <p className="text-xs text-[var(--dgr-text-secondary)]">
                    {user.email}
                  </p>
                </div>
              )}
              <a
                href="/settings"
                className="flex items-center gap-2.5 px-4 py-2.5 text-sm text-[var(--dgr-text)] transition-colors hover:bg-surface-100 dark:hover:bg-surface-800"
                onClick={() => setDropdownOpen(false)}
              >
                <User className="h-4 w-4" />
                Profile
              </a>
              <a
                href="/settings"
                className="flex items-center gap-2.5 px-4 py-2.5 text-sm text-[var(--dgr-text)] transition-colors hover:bg-surface-100 dark:hover:bg-surface-800"
                onClick={() => setDropdownOpen(false)}
              >
                <Settings className="h-4 w-4" />
                Settings
              </a>
              <div className="border-t border-[var(--dgr-border)]">
                <a
                  href="/api/auth/logout"
                  className="flex items-center gap-2.5 px-4 py-2.5 text-sm text-red-600 transition-colors hover:bg-surface-100 dark:hover:bg-surface-800"
                >
                  <LogOut className="h-4 w-4" />
                  Sign out
                </a>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
