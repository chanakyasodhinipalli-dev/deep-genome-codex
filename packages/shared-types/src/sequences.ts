/** Request payload for embedding-based sequence similarity search. */
export interface SequenceSearchRequest {
  sequence: string;
  database: "uploaded" | "uniprot";
  /** Maximum number of results to return. @default 20 */
  topK?: number;
  /** Minimum similarity score (0-1). @default 0.8 */
  similarityThreshold?: number;
}

/** A single hit from a sequence similarity search. */
export interface SequenceSearchResult {
  id: string;
  accession: string;
  name: string;
  organism: string;
  similarity: number;
  eValue?: number;
  alignmentLength?: number;
  sequence?: string;
}

/** BLAST program variants. */
export type BlastProgram = "blastp" | "blastn" | "blastx" | "tblastn" | "tblastx";

/** Request payload for a BLAST search. */
export interface BlastRequest {
  sequence: string;
  database: string;
  program: BlastProgram;
  evalue: number;
}

/** A single BLAST alignment hit. */
export interface BlastHit {
  accession: string;
  description: string;
  eValue: number;
  bitScore: number;
  identity: number;
  alignmentLength: number;
  queryStart: number;
  queryEnd: number;
  subjectStart: number;
  subjectEnd: number;
  alignedQuery: string;
  alignedSubject: string;
}

/** Full result set from a BLAST search. */
export interface BlastResult {
  hits: BlastHit[];
  queryLength: number;
  database: string;
  program: BlastProgram;
  searchTime: number;
}
