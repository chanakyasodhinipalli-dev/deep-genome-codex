"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAppStore } from "@/lib/stores/app-store";

interface ShortcutConfig {
  key: string;
  meta: boolean;
  shift?: boolean;
  description: string;
  action: () => void;
}

export function KeyboardShortcuts() {
  const router = useRouter();
  const {
    toggleCommandPalette,
    toggleChatPanel,
    toggleSidebar,
  } = useAppStore();

  useEffect(() => {
    const shortcuts: ShortcutConfig[] = [
      {
        key: "k",
        meta: true,
        description: "Open Command Palette",
        action: toggleCommandPalette,
      },
      {
        key: "/",
        meta: true,
        description: "Toggle Chat Panel",
        action: toggleChatPanel,
      },
      {
        key: "b",
        meta: true,
        description: "Toggle Sidebar",
        action: toggleSidebar,
      },
      {
        key: "n",
        meta: true,
        description: "New Project",
        action: () => router.push("/projects?new=true"),
      },
    ];

    function handleKeyDown(e: KeyboardEvent) {
      // Skip if user is typing in an input or textarea
      const target = e.target as HTMLElement;
      if (
        target.tagName === "INPUT" ||
        target.tagName === "TEXTAREA" ||
        target.tagName === "SELECT" ||
        target.isContentEditable
      ) {
        // Only allow Command Palette shortcut from inputs
        if ((e.metaKey || e.ctrlKey) && e.key === "k") {
          e.preventDefault();
          toggleCommandPalette();
        }
        return;
      }

      for (const shortcut of shortcuts) {
        const metaMatch = shortcut.meta
          ? e.metaKey || e.ctrlKey
          : !e.metaKey && !e.ctrlKey;
        const shiftMatch = shortcut.shift ? e.shiftKey : !e.shiftKey;
        const keyMatch = e.key.toLowerCase() === shortcut.key.toLowerCase();

        if (metaMatch && shiftMatch && keyMatch) {
          e.preventDefault();
          shortcut.action();
          return;
        }
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [router, toggleCommandPalette, toggleChatPanel, toggleSidebar]);

  // This component renders nothing -- it only registers event listeners
  return null;
}

/**
 * Utility to format shortcut keys for display.
 * Detects Mac vs non-Mac for proper modifier key display.
 */
export function formatShortcut(shortcut: string): string {
  const isMac =
    typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.userAgent);

  return shortcut
    .replace("Cmd", isMac ? "\u2318" : "Ctrl")
    .replace("Shift", isMac ? "\u21E7" : "Shift")
    .replace("Alt", isMac ? "\u2325" : "Alt");
}
