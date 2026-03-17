/** Supported dataset file formats. */
export type DatasetFormat = "fasta" | "vcf" | "bam" | "csv" | "pdf";

/** Processing lifecycle status of a dataset. */
export type DatasetStatus = "uploading" | "processing" | "ready" | "error";

/** Extensible metadata attached to a dataset. */
export interface DatasetMetadata {
  sequenceCount?: number;
  organism?: string;
  genomeAssembly?: string;
  custom: Record<string, unknown>;
}

/** A genomic / proteomic dataset uploaded by a user. */
export interface Dataset {
  id: string;
  orgId: string;
  projectId: string;
  name: string;
  description?: string;
  format: DatasetFormat;
  sizeBytes: number;
  status: DatasetStatus;
  s3Key: string;
  metadata: DatasetMetadata;
  createdAt: string;
  updatedAt: string;
  createdBy: string;
}

/** Pre-signed URL payload for direct-to-S3 uploads. */
export interface UploadPresignedUrl {
  url: string;
  fields: Record<string, string>;
  expiresAt: string;
}

/** Server-sent event emitted during dataset processing. */
export interface DatasetProcessingEvent {
  datasetId: string;
  status: DatasetStatus;
  /** Progress percentage, 0-100. */
  progress: number;
  message?: string;
  timestamp: string;
}
