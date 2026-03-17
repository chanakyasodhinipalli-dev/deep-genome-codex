"use client";

import { useState, useRef, useCallback } from "react";
import { X, Upload, FileText, AlertCircle, Check } from "lucide-react";
import { cn, formatBytes } from "@/lib/utils";
import { useUploadDataset } from "@/lib/api/datasets";
import { useProjects } from "@/lib/api/projects";

const ACCEPTED_FORMATS = [
  { ext: ".fasta", label: "FASTA", mime: "" },
  { ext: ".fa", label: "FASTA", mime: "" },
  { ext: ".fastq", label: "FASTQ", mime: "" },
  { ext: ".fq", label: "FASTQ", mime: "" },
  { ext: ".vcf", label: "VCF", mime: "" },
  { ext: ".csv", label: "CSV", mime: "text/csv" },
  { ext: ".tsv", label: "TSV", mime: "text/tab-separated-values" },
  { ext: ".bam", label: "BAM", mime: "" },
  { ext: ".bed", label: "BED", mime: "" },
  { ext: ".gff", label: "GFF", mime: "" },
];

const MAX_FILE_SIZE = 5 * 1024 * 1024 * 1024; // 5 GB

interface UploadModalProps {
  onClose: () => void;
  defaultProjectId?: string;
}

export function UploadModal({ onClose, defaultProjectId }: UploadModalProps) {
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [projectId, setProjectId] = useState(defaultProjectId || "");
  const [dragActive, setDragActive] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadComplete, setUploadComplete] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const uploadDataset = useUploadDataset();
  const { data: projects } = useProjects();

  const detectFormat = (fileName: string): string => {
    const lower = fileName.toLowerCase();
    for (const fmt of ACCEPTED_FORMATS) {
      if (lower.endsWith(fmt.ext)) return fmt.label.toLowerCase();
    }
    return "csv";
  };

  const validateFile = (f: File): string | null => {
    if (f.size > MAX_FILE_SIZE) {
      return `File size exceeds maximum of ${formatBytes(MAX_FILE_SIZE)}`;
    }
    const ext = f.name.toLowerCase();
    const valid = ACCEPTED_FORMATS.some((fmt) => ext.endsWith(fmt.ext));
    if (!valid) {
      return `Unsupported file format. Accepted: ${ACCEPTED_FORMATS.map((f) => f.ext).join(", ")}`;
    }
    return null;
  };

  const handleFile = useCallback(
    (f: File) => {
      const validationError = validateFile(f);
      if (validationError) {
        setError(validationError);
        return;
      }
      setError(null);
      setFile(f);
      if (!name) {
        setName(f.name.replace(/\.[^/.]+$/, ""));
      }
    },
    [name]
  );

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragActive(false);
      const droppedFile = e.dataTransfer.files[0];
      if (droppedFile) handleFile(droppedFile);
    },
    [handleFile]
  );

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setDragActive(true);
  };

  const handleDragLeave = () => {
    setDragActive(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file || !name || !projectId) return;

    setUploading(true);
    setError(null);

    try {
      const response = await uploadDataset.mutateAsync({
        name,
        description,
        format: detectFormat(file.name),
        projectId,
        fileName: file.name,
        fileSize: file.size,
      });

      // Upload file to presigned URL
      const xhr = new XMLHttpRequest();
      xhr.open("PUT", response.uploadUrl);

      xhr.upload.addEventListener("progress", (event) => {
        if (event.lengthComputable) {
          setUploadProgress(Math.round((event.loaded / event.total) * 100));
        }
      });

      await new Promise<void>((resolve, reject) => {
        xhr.onload = () => {
          if (xhr.status >= 200 && xhr.status < 300) {
            resolve();
          } else {
            reject(new Error(`Upload failed with status ${xhr.status}`));
          }
        };
        xhr.onerror = () => reject(new Error("Upload failed"));
        xhr.send(file);
      });

      setUploadComplete(true);
      setTimeout(onClose, 1500);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Upload failed. Please try again."
      );
      setUploadProgress(0);
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 animate-fade-in">
      <div className="relative w-full max-w-lg rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6 shadow-2xl animate-slide-up">
        <button
          onClick={onClose}
          className="absolute right-4 top-4 rounded-lg p-1.5 text-[var(--dgr-text-secondary)] transition-colors hover:bg-surface-100 dark:hover:bg-surface-800"
        >
          <X className="h-5 w-5" />
        </button>

        <h2 className="text-lg font-semibold text-[var(--dgr-text)]">
          Upload Dataset
        </h2>
        <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
          Upload a genomic or proteomic dataset file.
        </p>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          {/* Drop zone */}
          <div
            onDrop={handleDrop}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onClick={() => fileInputRef.current?.click()}
            className={cn(
              "flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-8 transition-colors",
              dragActive
                ? "border-accent-500 bg-accent-50 dark:bg-accent-900/10"
                : "border-[var(--dgr-border)] hover:border-surface-400 hover:bg-surface-50 dark:hover:bg-surface-800/50",
              file && "border-green-500 bg-green-50 dark:bg-green-900/10"
            )}
          >
            <input
              ref={fileInputRef}
              type="file"
              className="hidden"
              accept={ACCEPTED_FORMATS.map((f) => f.ext).join(",")}
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleFile(f);
              }}
            />
            {file ? (
              <>
                <FileText className="h-8 w-8 text-green-600" />
                <p className="mt-2 text-sm font-medium text-[var(--dgr-text)]">
                  {file.name}
                </p>
                <p className="text-xs text-[var(--dgr-text-secondary)]">
                  {formatBytes(file.size)} &middot;{" "}
                  {detectFormat(file.name).toUpperCase()}
                </p>
              </>
            ) : (
              <>
                <Upload className="h-8 w-8 text-[var(--dgr-text-secondary)]" />
                <p className="mt-2 text-sm font-medium text-[var(--dgr-text)]">
                  Drop a file here or click to browse
                </p>
                <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                  FASTA, FASTQ, VCF, CSV, TSV, BAM, BED, GFF (up to 5 GB)
                </p>
              </>
            )}
          </div>

          {/* Name */}
          <div>
            <label className="block text-sm font-medium text-[var(--dgr-text)]">
              Name
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              className="mt-1 w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] placeholder:text-[var(--dgr-text-secondary)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              placeholder="e.g., BRCA1 Variants"
            />
          </div>

          {/* Description */}
          <div>
            <label className="block text-sm font-medium text-[var(--dgr-text)]">
              Description
            </label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={2}
              className="mt-1 w-full resize-none rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] placeholder:text-[var(--dgr-text-secondary)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
              placeholder="Brief description of the dataset"
            />
          </div>

          {/* Project selection */}
          <div>
            <label className="block text-sm font-medium text-[var(--dgr-text)]">
              Project
            </label>
            <select
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
              required
              className="mt-1 w-full rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2 text-sm text-[var(--dgr-text)] focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
            >
              <option value="">Select a project</option>
              {projects?.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.name}
                </option>
              ))}
            </select>
          </div>

          {/* Error */}
          {error && (
            <div className="flex items-start gap-2 rounded-lg bg-red-50 px-3 py-2.5 dark:bg-red-900/20">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600 dark:text-red-400" />
              <p className="text-sm text-red-700 dark:text-red-400">{error}</p>
            </div>
          )}

          {/* Progress bar */}
          {uploading && (
            <div>
              <div className="flex items-center justify-between text-xs text-[var(--dgr-text-secondary)]">
                <span>Uploading...</span>
                <span>{uploadProgress}%</span>
              </div>
              <div className="mt-1 h-2 overflow-hidden rounded-full bg-surface-200 dark:bg-surface-700">
                <div
                  className="h-full rounded-full bg-accent-500 transition-all duration-300"
                  style={{ width: `${uploadProgress}%` }}
                />
              </div>
            </div>
          )}

          {/* Success */}
          {uploadComplete && (
            <div className="flex items-center gap-2 rounded-lg bg-green-50 px-3 py-2.5 dark:bg-green-900/20">
              <Check className="h-4 w-4 text-green-600 dark:text-green-400" />
              <p className="text-sm text-green-700 dark:text-green-400">
                Upload complete! Processing will begin shortly.
              </p>
            </div>
          )}

          {/* Actions */}
          <div className="flex items-center justify-end gap-3 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-[var(--dgr-border)] px-4 py-2 text-sm font-medium text-[var(--dgr-text)] transition-colors hover:bg-surface-100 dark:hover:bg-surface-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={!file || !name || !projectId || uploading}
              className="rounded-lg bg-primary-700 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-primary-600 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {uploading ? "Uploading..." : "Upload"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
