import clsx, { type ClassValue } from "clsx";

export function cn(...inputs: ClassValue[]): string {
  return clsx(inputs);
}

export function formatBytes(bytes: number): string {
  if (bytes === 0) return "0 B";
  const k = 1024;
  const sizes = ["B", "KB", "MB", "GB", "TB"];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  const value = bytes / Math.pow(k, i);
  return `${value.toFixed(i === 0 ? 0 : 1)} ${sizes[i]}`;
}

export function formatDate(date: string | Date): string {
  const d = typeof date === "string" ? new Date(date) : date;
  const now = new Date();
  const diffMs = now.getTime() - d.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMs / 3600000);
  const diffDays = Math.floor(diffMs / 86400000);

  if (diffMins < 1) return "Just now";
  if (diffMins < 60) return `${diffMins}m ago`;
  if (diffHours < 24) return `${diffHours}h ago`;
  if (diffDays < 7) return `${diffDays}d ago`;

  return d.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: d.getFullYear() !== now.getFullYear() ? "numeric" : undefined,
  });
}

export function truncate(str: string, maxLen: number): string {
  if (str.length <= maxLen) return str;
  return str.slice(0, maxLen - 1) + "\u2026";
}

export function generateId(): string {
  return crypto.randomUUID();
}

export function detectSequenceType(
  sequence: string
): "dna" | "rna" | "protein" | "unknown" {
  const cleaned = sequence.replace(/[\s\d>].*\n?/g, "").toUpperCase();
  if (!cleaned) return "unknown";

  const dnaChars = new Set(["A", "T", "G", "C", "N"]);
  const rnaChars = new Set(["A", "U", "G", "C", "N"]);
  const proteinChars = new Set([
    "A", "R", "N", "D", "C", "E", "Q", "G", "H", "I",
    "L", "K", "M", "F", "P", "S", "T", "W", "Y", "V",
    "B", "Z", "X",
  ]);

  const chars = [...cleaned];
  const isDna = chars.every((c) => dnaChars.has(c));
  const isRna = chars.every((c) => rnaChars.has(c));
  const isProtein = chars.every((c) => proteinChars.has(c));

  if (cleaned.includes("U") && isRna) return "rna";
  if (isDna) return "dna";
  if (isProtein) return "protein";
  return "unknown";
}
