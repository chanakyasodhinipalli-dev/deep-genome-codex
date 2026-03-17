"use client";

import {
  useState,
  useEffect,
  useCallback,
  useRef,
  useMemo,
} from "react";
import { useRouter } from "next/navigation";
import {
  Search,
  LayoutDashboard,
  FolderOpen,
  Database,
  Dna,
  Activity,
  Box,
  GitFork,
  FileBarChart,
  Plus,
  Upload,
  MessageSquare,
  Settings,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAppStore } from "@/lib/stores/app-store";

interface Command {
  id: string;
  label: string;
  category: "navigation" | "projects" | "analyses" | "actions";
  icon: LucideIcon;
  shortcut?: string;
  action: () => void;
}

const CATEGORY_LABELS: Record<string, string> = {
  navigation: "Navigation",
  projects: "Projects",
  analyses: "Analyses",
  actions: "Actions",
};

const CATEGORY_ORDER = ["navigation", "actions", "analyses", "projects"];

function fuzzyMatch(query: string, target: string): boolean {
  const lowerQuery = query.toLowerCase();
  const lowerTarget = target.toLowerCase();

  if (lowerTarget.includes(lowerQuery)) return true;

  let queryIdx = 0;
  for (let i = 0; i < lowerTarget.length && queryIdx < lowerQuery.length; i++) {
    if (lowerTarget[i] === lowerQuery[queryIdx]) {
      queryIdx++;
    }
  }
  return queryIdx === lowerQuery.length;
}

function useRecentCommands() {
  const [recent, setRecent] = useState<string[]>([]);

  useEffect(() => {
    try {
      const stored = localStorage.getItem("dgr-recent-commands");
      if (stored) setRecent(JSON.parse(stored));
    } catch {
      // Ignore
    }
  }, []);

  const addRecent = useCallback((commandId: string) => {
    setRecent((prev) => {
      const updated = [commandId, ...prev.filter((id) => id !== commandId)].slice(
        0,
        5
      );
      try {
        localStorage.setItem("dgr-recent-commands", JSON.stringify(updated));
      } catch {
        // Ignore
      }
      return updated;
    });
  }, []);

  return { recent, addRecent };
}

export function CommandPalette() {
  const router = useRouter();
  const {
    commandPaletteOpen,
    setCommandPaletteOpen,
    toggleChatPanel,
    toggleSidebar,
  } = useAppStore();
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const { recent, addRecent } = useRecentCommands();

  const commands: Command[] = useMemo(
    () => [
      {
        id: "nav-dashboard",
        label: "Go to Dashboard",
        category: "navigation",
        icon: LayoutDashboard,
        action: () => router.push("/"),
      },
      {
        id: "nav-projects",
        label: "Go to Projects",
        category: "navigation",
        icon: FolderOpen,
        action: () => router.push("/projects"),
      },
      {
        id: "nav-datasets",
        label: "Go to Datasets",
        category: "navigation",
        icon: Database,
        action: () => router.push("/datasets"),
      },
      {
        id: "nav-sequence",
        label: "Go to Sequence Analysis",
        category: "navigation",
        icon: Dna,
        action: () => router.push("/sequence"),
      },
      {
        id: "nav-analyses",
        label: "Go to Analyses",
        category: "navigation",
        icon: Activity,
        action: () => router.push("/analyses"),
      },
      {
        id: "nav-structures",
        label: "Go to Structure Prediction",
        category: "navigation",
        icon: Box,
        action: () => router.push("/structures"),
      },
      {
        id: "nav-pathways",
        label: "Go to Pathway Analysis",
        category: "navigation",
        icon: GitFork,
        action: () => router.push("/pathways"),
      },
      {
        id: "nav-reports",
        label: "Go to Reports",
        category: "navigation",
        icon: FileBarChart,
        action: () => router.push("/reports"),
      },
      {
        id: "action-new-project",
        label: "New Project",
        category: "projects",
        icon: Plus,
        shortcut: "Cmd+N",
        action: () => router.push("/projects?new=true"),
      },
      {
        id: "action-new-analysis",
        label: "New Analysis",
        category: "analyses",
        icon: Activity,
        action: () => router.push("/analyses?new=true"),
      },
      {
        id: "action-new-structure",
        label: "New Structure Prediction",
        category: "analyses",
        icon: Box,
        action: () => router.push("/structures"),
      },
      {
        id: "action-new-pathway",
        label: "New Pathway Analysis",
        category: "analyses",
        icon: GitFork,
        action: () => router.push("/pathways"),
      },
      {
        id: "action-new-report",
        label: "New Report",
        category: "analyses",
        icon: FileBarChart,
        action: () => router.push("/reports/new"),
      },
      {
        id: "action-upload",
        label: "Upload Dataset",
        category: "actions",
        icon: Upload,
        action: () => router.push("/datasets?upload=true"),
      },
      {
        id: "action-chat",
        label: "Open AI Chat",
        category: "actions",
        icon: MessageSquare,
        shortcut: "Cmd+/",
        action: () => toggleChatPanel(),
      },
      {
        id: "action-sidebar",
        label: "Toggle Sidebar",
        category: "actions",
        icon: Settings,
        shortcut: "Cmd+B",
        action: () => toggleSidebar(),
      },
    ],
    [router, toggleChatPanel, toggleSidebar]
  );

  const filteredCommands = useMemo(() => {
    if (!query.trim()) {
      // Show recent commands first, then all commands
      const recentCommands = recent
        .map((id) => commands.find((c) => c.id === id))
        .filter(Boolean) as Command[];
      const others = commands.filter((c) => !recent.includes(c.id));
      return { recent: recentCommands, commands: others };
    }

    const matched = commands.filter((cmd) => fuzzyMatch(query, cmd.label));
    return { recent: [], commands: matched };
  }, [query, commands, recent]);

  const allVisible = useMemo(
    () => [...filteredCommands.recent, ...filteredCommands.commands],
    [filteredCommands]
  );

  // Reset selection when query changes
  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  // Focus input when opened
  useEffect(() => {
    if (commandPaletteOpen) {
      setQuery("");
      setSelectedIndex(0);
      setTimeout(() => inputRef.current?.focus(), 50);
    }
  }, [commandPaletteOpen]);

  // Register global shortcut
  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        setCommandPaletteOpen(!commandPaletteOpen);
      }
    }
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [commandPaletteOpen, setCommandPaletteOpen]);

  const executeCommand = useCallback(
    (cmd: Command) => {
      addRecent(cmd.id);
      setCommandPaletteOpen(false);
      cmd.action();
    },
    [addRecent, setCommandPaletteOpen]
  );

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      switch (e.key) {
        case "ArrowDown":
          e.preventDefault();
          setSelectedIndex((prev) =>
            prev < allVisible.length - 1 ? prev + 1 : 0
          );
          break;
        case "ArrowUp":
          e.preventDefault();
          setSelectedIndex((prev) =>
            prev > 0 ? prev - 1 : allVisible.length - 1
          );
          break;
        case "Enter":
          e.preventDefault();
          if (allVisible[selectedIndex]) {
            executeCommand(allVisible[selectedIndex]);
          }
          break;
        case "Escape":
          e.preventDefault();
          setCommandPaletteOpen(false);
          break;
      }
    },
    [allVisible, selectedIndex, executeCommand, setCommandPaletteOpen]
  );

  // Scroll selected item into view
  useEffect(() => {
    const item = listRef.current?.children[selectedIndex] as HTMLElement;
    if (item) {
      item.scrollIntoView({ block: "nearest" });
    }
  }, [selectedIndex]);

  if (!commandPaletteOpen) return null;

  // Group commands by category
  const groupedCommands = new Map<string, Command[]>();
  for (const cmd of filteredCommands.commands) {
    const group = groupedCommands.get(cmd.category) ?? [];
    group.push(cmd);
    groupedCommands.set(cmd.category, group);
  }

  let flatIndex = filteredCommands.recent.length; // offset for recent items

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-[15vh]">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={() => setCommandPaletteOpen(false)}
      />

      {/* Palette */}
      <div className="relative w-full max-w-lg rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] shadow-2xl animate-fade-in">
        {/* Search input */}
        <div className="flex items-center gap-3 border-b border-[var(--dgr-border)] px-4">
          <Search className="h-4 w-4 shrink-0 text-[var(--dgr-text-secondary)]" />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Type a command or search..."
            className="flex-1 bg-transparent py-4 text-sm text-[var(--dgr-text)] placeholder-surface-400 focus:outline-none"
          />
          <kbd className="hidden rounded border border-[var(--dgr-border)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--dgr-text-secondary)] sm:block">
            ESC
          </kbd>
        </div>

        {/* Results */}
        <div
          ref={listRef}
          className="max-h-80 overflow-y-auto p-2"
          role="listbox"
        >
          {allVisible.length === 0 && (
            <div className="py-8 text-center text-sm text-[var(--dgr-text-secondary)]">
              No commands found
            </div>
          )}

          {/* Recent commands */}
          {filteredCommands.recent.length > 0 && (
            <>
              <div className="px-2 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-wider text-[var(--dgr-text-secondary)]">
                Recent
              </div>
              {filteredCommands.recent.map((cmd, idx) => {
                const Icon = cmd.icon;
                return (
                  <button
                    key={cmd.id}
                    onClick={() => executeCommand(cmd)}
                    onMouseEnter={() => setSelectedIndex(idx)}
                    className={cn(
                      "flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm transition-colors",
                      selectedIndex === idx
                        ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                        : "text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
                    )}
                    role="option"
                    aria-selected={selectedIndex === idx}
                  >
                    <Icon className="h-4 w-4 shrink-0 opacity-60" />
                    <span className="flex-1">{cmd.label}</span>
                    {cmd.shortcut && (
                      <kbd className="rounded border border-[var(--dgr-border)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--dgr-text-secondary)]">
                        {cmd.shortcut}
                      </kbd>
                    )}
                  </button>
                );
              })}
            </>
          )}

          {/* Grouped commands */}
          {CATEGORY_ORDER.map((cat) => {
            const cmds = groupedCommands.get(cat);
            if (!cmds || cmds.length === 0) return null;

            return (
              <div key={cat}>
                <div className="px-2 pb-1 pt-3 text-[10px] font-semibold uppercase tracking-wider text-[var(--dgr-text-secondary)]">
                  {CATEGORY_LABELS[cat]}
                </div>
                {cmds.map((cmd) => {
                  const currentIndex = flatIndex++;
                  const Icon = cmd.icon;
                  return (
                    <button
                      key={cmd.id}
                      onClick={() => executeCommand(cmd)}
                      onMouseEnter={() => setSelectedIndex(currentIndex)}
                      className={cn(
                        "flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm transition-colors",
                        selectedIndex === currentIndex
                          ? "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-400"
                          : "text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
                      )}
                      role="option"
                      aria-selected={selectedIndex === currentIndex}
                    >
                      <Icon className="h-4 w-4 shrink-0 opacity-60" />
                      <span className="flex-1">{cmd.label}</span>
                      {cmd.shortcut && (
                        <kbd className="rounded border border-[var(--dgr-border)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--dgr-text-secondary)]">
                          {cmd.shortcut}
                        </kbd>
                      )}
                    </button>
                  );
                })}
              </div>
            );
          })}
        </div>

        {/* Footer hint */}
        <div className="flex items-center gap-4 border-t border-[var(--dgr-border)] px-4 py-2 text-[10px] text-[var(--dgr-text-secondary)]">
          <span className="flex items-center gap-1">
            <kbd className="rounded border border-[var(--dgr-border)] px-1 py-0.5 font-medium">
              &uarr;&darr;
            </kbd>
            Navigate
          </span>
          <span className="flex items-center gap-1">
            <kbd className="rounded border border-[var(--dgr-border)] px-1 py-0.5 font-medium">
              &crarr;
            </kbd>
            Select
          </span>
          <span className="flex items-center gap-1">
            <kbd className="rounded border border-[var(--dgr-border)] px-1 py-0.5 font-medium">
              esc
            </kbd>
            Close
          </span>
        </div>
      </div>
    </div>
  );
}
