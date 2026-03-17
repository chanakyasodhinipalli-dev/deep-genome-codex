"use client";

import { useRef, useMemo } from "react";
import { Upload, Clipboard, Trash2, Dna } from "lucide-react";
import { cn, detectSequenceType } from "@/lib/utils";

interface SequenceInputProps {
  value: string;
  onChange: (value: string) => void;
  className?: string;
}

const typeLabels = {
  dna: { label: "DNA", color: "text-blue-600 bg-blue-100 dark:bg-blue-900/30 dark:text-blue-400" },
  rna: { label: "RNA", color: "text-purple-600 bg-purple-100 dark:bg-purple-900/30 dark:text-purple-400" },
  protein: { label: "Protein", color: "text-green-600 bg-green-100 dark:bg-green-900/30 dark:text-green-400" },
  unknown: { label: "Unknown", color: "text-surface-500 bg-surface-100 dark:bg-surface-800 dark:text-surface-400" },
};

export function SequenceInput({
  value,
  onChange,
  className,
}: SequenceInputProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);

  const sequenceType = useMemo(() => detectSequenceType(value), [value]);
  const lineCount = useMemo(() => {
    if (!value) return 1;
    return value.split("\n").length;
  }, [value]);

  const handlePaste = async () => {
    try {
      const text = await navigator.clipboard.readText();
      onChange(text);
    } catch {
      // Clipboard permission denied
    }
  };

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (event) => {
      const text = event.target?.result;
      if (typeof text === "string") {
        onChange(text);
      }
    };
    reader.readAsText(file);
    e.target.value = "";
  };

  return (
    <div className={cn("flex flex-col", className)}>
      <div className="flex items-center justify-between border-b border-[var(--dgr-border)] bg-surface-50 px-4 py-2 dark:bg-surface-800/50">
        <div className="flex items-center gap-2">
          <Dna className="h-4 w-4 text-[var(--dgr-text-secondary)]" />
          <span className="text-xs font-medium text-[var(--dgr-text-secondary)]">
            Sequence Input
          </span>
          {value && (
            <span
              className={cn(
                "rounded-full px-2 py-0.5 text-xs font-medium",
                typeLabels[sequenceType].color
              )}
            >
              {typeLabels[sequenceType].label}
            </span>
          )}
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={handlePaste}
            className="flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-[var(--dgr-text-secondary)] transition-colors hover:bg-surface-200 dark:hover:bg-surface-700"
            title="Paste from clipboard"
          >
            <Clipboard className="h-3.5 w-3.5" />
            Paste
          </button>
          <button
            onClick={() => fileInputRef.current?.click()}
            className="flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-[var(--dgr-text-secondary)] transition-colors hover:bg-surface-200 dark:hover:bg-surface-700"
            title="Upload file"
          >
            <Upload className="h-3.5 w-3.5" />
            File
          </button>
          {value && (
            <button
              onClick={() => onChange("")}
              className="flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-red-500 transition-colors hover:bg-red-50 dark:hover:bg-red-900/20"
              title="Clear"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear
            </button>
          )}
          <input
            ref={fileInputRef}
            type="file"
            className="hidden"
            accept=".fasta,.fa,.fna,.faa,.txt"
            onChange={handleFileUpload}
          />
        </div>
      </div>

      <div className="relative flex flex-1">
        {/* Line numbers */}
        <div className="w-12 shrink-0 select-none border-r border-[var(--dgr-border)] bg-surface-50 py-3 text-right dark:bg-surface-800/50">
          {Array.from({ length: lineCount }, (_, i) => (
            <div
              key={i}
              className="px-2 text-xs leading-6 text-surface-400 dark:text-surface-600"
            >
              {i + 1}
            </div>
          ))}
        </div>

        {/* Textarea */}
        <textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={">sequence_name\nATGCGATCGATCGATCG..."}
          spellCheck={false}
          className="flex-1 resize-none bg-[var(--dgr-bg-secondary)] p-3 font-mono text-sm leading-6 text-[var(--dgr-text)] placeholder:text-[var(--dgr-text-secondary)] focus:outline-none"
        />
      </div>

      {value && (
        <div className="flex items-center gap-4 border-t border-[var(--dgr-border)] bg-surface-50 px-4 py-1.5 text-xs text-[var(--dgr-text-secondary)] dark:bg-surface-800/50">
          <span>{lineCount} lines</span>
          <span>
            {value.replace(/[>\s].*\n?/g, "").replace(/\s/g, "").length}{" "}
            residues
          </span>
        </div>
      )}
    </div>
  );
}
