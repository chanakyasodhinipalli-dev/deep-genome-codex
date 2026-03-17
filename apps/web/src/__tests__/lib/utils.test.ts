import { describe, it, expect } from "vitest";
import {
  cn,
  formatBytes,
  formatDate,
  truncate,
  detectSequenceType,
} from "@/lib/utils";

// ---------------------------------------------------------------------------
// cn (classname merging)
// ---------------------------------------------------------------------------

describe("cn", () => {
  it("merges class strings", () => {
    expect(cn("foo", "bar")).toBe("foo bar");
  });

  it("handles conditional classes", () => {
    expect(cn("base", false && "hidden", "visible")).toBe("base visible");
  });

  it("handles undefined and null inputs", () => {
    expect(cn("base", undefined, null)).toBe("base");
  });

  it("returns empty string for no input", () => {
    expect(cn()).toBe("");
  });

  it("deduplicates when using clsx semantics", () => {
    expect(cn("a", "b", "a")).toBe("a b a");
  });
});

// ---------------------------------------------------------------------------
// formatBytes
// ---------------------------------------------------------------------------

describe("formatBytes", () => {
  it("returns '0 B' for zero bytes", () => {
    expect(formatBytes(0)).toBe("0 B");
  });

  it("formats bytes correctly", () => {
    expect(formatBytes(512)).toBe("512 B");
  });

  it("formats kilobytes", () => {
    expect(formatBytes(1024)).toBe("1.0 KB");
    expect(formatBytes(1536)).toBe("1.5 KB");
  });

  it("formats megabytes", () => {
    expect(formatBytes(1048576)).toBe("1.0 MB");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.0 MB");
  });

  it("formats gigabytes", () => {
    expect(formatBytes(1073741824)).toBe("1.0 GB");
  });

  it("formats terabytes", () => {
    expect(formatBytes(1099511627776)).toBe("1.0 TB");
  });

  it("formats fractional sizes with one decimal", () => {
    expect(formatBytes(1.5 * 1024 * 1024 * 1024)).toBe("1.5 GB");
  });
});

// ---------------------------------------------------------------------------
// formatDate
// ---------------------------------------------------------------------------

describe("formatDate", () => {
  it('returns "Just now" for very recent dates', () => {
    const now = new Date();
    expect(formatDate(now)).toBe("Just now");
  });

  it("returns minutes ago for recent dates", () => {
    const fiveMinAgo = new Date(Date.now() - 5 * 60 * 1000);
    expect(formatDate(fiveMinAgo)).toBe("5m ago");
  });

  it("returns hours ago for dates within a day", () => {
    const threeHoursAgo = new Date(Date.now() - 3 * 3600 * 1000);
    expect(formatDate(threeHoursAgo)).toBe("3h ago");
  });

  it("returns days ago for dates within a week", () => {
    const twoDaysAgo = new Date(Date.now() - 2 * 86400 * 1000);
    expect(formatDate(twoDaysAgo)).toBe("2d ago");
  });

  it("returns formatted date for older dates", () => {
    const oldDate = new Date("2023-03-15T10:00:00Z");
    const result = formatDate(oldDate);
    // Should contain the month and day
    expect(result).toMatch(/Mar/);
    expect(result).toMatch(/15/);
  });

  it("accepts string dates", () => {
    const now = new Date().toISOString();
    expect(formatDate(now)).toBe("Just now");
  });
});

// ---------------------------------------------------------------------------
// truncate
// ---------------------------------------------------------------------------

describe("truncate", () => {
  it("returns string unchanged if under maxLen", () => {
    expect(truncate("hello", 10)).toBe("hello");
  });

  it("returns string unchanged if exactly maxLen", () => {
    expect(truncate("hello", 5)).toBe("hello");
  });

  it("truncates and adds ellipsis for long strings", () => {
    const result = truncate("hello world", 8);
    expect(result).toBe("hello w\u2026");
    expect(result.length).toBe(8);
  });

  it("handles empty string", () => {
    expect(truncate("", 5)).toBe("");
  });

  it("handles maxLen of 1", () => {
    expect(truncate("hello", 1)).toBe("\u2026");
  });
});

// ---------------------------------------------------------------------------
// detectSequenceType
// ---------------------------------------------------------------------------

describe("detectSequenceType", () => {
  it("detects DNA sequences", () => {
    expect(detectSequenceType("ATGCATGCATGC")).toBe("dna");
  });

  it("detects DNA with N (ambiguous base)", () => {
    expect(detectSequenceType("ATGCNNATGC")).toBe("dna");
  });

  it("detects RNA sequences (contains U)", () => {
    expect(detectSequenceType("AUGCAUGCAUGC")).toBe("rna");
  });

  it("detects protein sequences", () => {
    expect(detectSequenceType("MATLEKLMKAFESLK")).toBe("protein");
  });

  it('returns "unknown" for empty input', () => {
    expect(detectSequenceType("")).toBe("unknown");
  });

  it('returns "unknown" for invalid characters', () => {
    expect(detectSequenceType("123456")).toBe("unknown");
  });

  it("handles FASTA header lines gracefully", () => {
    const fasta = ">gene1\nATGCATGC\n>gene2\nATGCATGC";
    const result = detectSequenceType(fasta);
    // After stripping headers, should detect DNA
    expect(result).toBe("dna");
  });

  it("handles lowercase input", () => {
    expect(detectSequenceType("atgcatgc")).toBe("dna");
  });

  it("handles whitespace in sequence", () => {
    expect(detectSequenceType("ATG CAT GCA TGC")).toBe("dna");
  });

  it("distinguishes protein from DNA by non-ATGCN characters", () => {
    // 'L' and 'M' are protein-only amino acids not in DNA set
    expect(detectSequenceType("MLLKFPPWWY")).toBe("protein");
  });
});
