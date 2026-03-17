# User Manual

End-user guide for the Deep Genome Research platform.

---

## Table of Contents

- [Getting Started](#getting-started)
- [Dashboard](#dashboard)
- [Sequence Analysis](#sequence-analysis)
- [Structure Prediction](#structure-prediction)
- [Pathway Analysis](#pathway-analysis)
- [AI Research Assistant (RAG Chat)](#ai-research-assistant-rag-chat)
- [Research Workflows (Agentic AI)](#research-workflows-agentic-ai)
- [Dataset Management](#dataset-management)
- [Report Generation](#report-generation)
- [Genomics Analysis](#genomics-analysis)
- [Protein Design](#protein-design)
- [CRISPR Guide Design](#crispr-guide-design)
- [Single-Cell RNA-seq](#single-cell-rna-seq)
- [Admin Console](#admin-console)
- [Billing and Subscriptions](#billing-and-subscriptions)
- [Keyboard Shortcuts](#keyboard-shortcuts)

---

## Getting Started

### Creating an Account

1. Navigate to the Deep Genome Research login page
2. Click **Sign Up** to create a new account via Auth0
3. Choose your authentication method (email/password, Google, GitHub, or enterprise SSO)
4. Complete the onboarding wizard:
   - **Step 1**: Select your role (researcher, lab manager, bioinformatician, student)
   - **Step 2**: Create or join an organization
   - **Step 3**: Create your first project
5. You will be redirected to the main dashboard

### User Roles

| Role | Capabilities |
|------|-------------|
| **Owner** | Full control: billing, team management, organization settings, all features |
| **Admin** | User management, project creation, SSO configuration, all analysis features |
| **Member** | Run analyses, upload datasets, create reports, view all shared projects |
| **Viewer** | Read-only access to shared projects, reports, and analysis results |

### Plan Tiers

| Tier | Price | Highlights |
|------|-------|-----------|
| **Academic** | Free | Unlimited basic analyses, community support, ideal for students and academic researchers |
| **Starter** | $3,500/yr | 5 team members, GPU structure prediction, priority support |
| **Professional** | $15,000/yr | 25 team members, all AI models, custom pipelines, SSO |
| **Enterprise** | Custom | Unlimited users, HIPAA/HITRUST, customer VPC, dedicated support |

---

## Dashboard

The dashboard is your command center after logging in.

### Overview Cards

- **Active Analyses** - Number of currently running research workflows
- **Datasets** - Total uploaded datasets in your organization
- **Projects** - Active research projects
- **Team Members** - Number of users in your organization

### Recent Activity

A chronological feed showing:
- BLAST search completions
- Dataset uploads and processing status
- Report generation completions
- Structure prediction results
- Agent workflow status updates

### Quick Actions

| Action | Description |
|--------|-------------|
| **New Analysis** | Start a new research workflow with the AI orchestrator |
| **Upload Dataset** | Upload FASTA, VCF, BAM, CSV, or PDF files |
| **Ask AI** | Open the RAG chatbot for quick questions |
| **View Reports** | Browse generated research reports |

---

## Sequence Analysis

The Sequence Analysis workbench provides tools for protein and DNA/RNA sequence investigation.

### Sequence Editor

The workbench features a Monaco-based editor with:
- **FASTA syntax highlighting** - Automatic header and sequence colorization
- **Auto-detection** - Automatically identifies DNA, RNA, or protein sequences
- **Validation** - Real-time validation of sequence characters and format

### Similarity Search

1. Paste or type a protein or DNA sequence in the editor
2. Click **Search Similar**
3. The system generates embeddings (ESM-2 for proteins, DNABERT-2 for DNA) and queries the Qdrant vector database
4. Results show top-k similar sequences ranked by cosine similarity
5. Each result includes: accession, name, organism, similarity score, and alignment preview

### BLAST Search

1. Enter a sequence and select the BLAST program:
   - **blastp** - Protein query vs protein database
   - **blastn** - Nucleotide query vs nucleotide database
   - **blastx** - Translated nucleotide query vs protein database
   - **tblastn** - Protein query vs translated nucleotide database
   - **tblastx** - Translated nucleotide vs translated nucleotide
2. Select the target database (nr, swissprot, pdb)
3. Configure parameters (E-value threshold, max targets, identity cutoff)
4. Click **Submit BLAST**
5. Jobs run asynchronously; you will be notified when complete
6. Results include: hit table, alignments, E-values, bit scores, identity percentages

### Sequence Annotation

For any entered sequence, the platform computes:

**Protein sequences:**
- Molecular weight (Daltons)
- Isoelectric point (pI)
- Amino acid composition (all 20 residues)
- Extinction coefficient
- Instability index
- Aromaticity (Phe + Trp + Tyr fraction)

**DNA/RNA sequences:**
- Molecular weight
- GC content
- Nucleotide composition
- Melting temperature (basic estimation)

---

## Structure Prediction

### Running a Prediction

1. Navigate to **Structure** from the sidebar
2. Enter a protein sequence or select one from a previous analysis
3. Choose a prediction model:
   - **ESMFold** - Fast, single-sequence prediction (seconds)
   - **Chai-1** - High-accuracy multi-chain prediction (minutes)
   - **Boltz-2** - Structure + binding affinity prediction (minutes)
4. Click **Predict Structure**
5. The job is queued for GPU processing

### 3D Structure Viewer (Mol*)

Once prediction completes, the Mol* viewer displays:
- **3D Ribbon diagram** - Interactive rotation, zoom, and pan
- **Color by confidence** - pLDDT coloring (blue = high, red = low)
- **Residue selection** - Click residues to see detailed metrics
- **Surface view** - Toggle between cartoon, surface, and ball-and-stick
- **Superposition** - Overlay multiple structures for comparison

### Quality Metrics

| Metric | Description | Good Score |
|--------|-------------|-----------|
| **pLDDT** | Per-residue confidence (0-100) | > 70 (confident), > 90 (very high) |
| **pTM** | Predicted template modeling score | > 0.5 (good fold) |
| **PAE** | Predicted aligned error | Lower = better inter-domain accuracy |

---

## Pathway Analysis

### Running an Enrichment Analysis

1. Navigate to **Pathways** from the sidebar
2. Enter a gene list (one gene symbol per line) or upload from a dataset
3. Select databases to query:
   - **KEGG** - Metabolic and signaling pathways
   - **Reactome** - Curated biological pathways
   - **WikiPathways** - Community-curated pathways
4. Set significance threshold (default: FDR < 0.05)
5. Click **Run Enrichment**

### Network Visualization (Cytoscape)

The pathway explorer renders an interactive network graph:
- **Nodes** represent genes, proteins, metabolites, complexes, drugs, or diseases
- **Edges** represent interactions (activation, inhibition, binding, catalysis)
- **Color coding** by node type and significance
- **Layout algorithms** (force-directed, hierarchical, circular)
- **Filtering** by interaction type, confidence score, or pathway membership

### Protein-Protein Interactions (STRING)

Query STRING for interaction networks with configurable confidence thresholds:
- Low confidence: 0.15
- Medium confidence: 0.40
- High confidence: 0.70
- Highest confidence: 0.90

### Drug Target Identification

The pathway analysis can identify drug targets via Open Targets Platform:
- Approved drugs targeting your gene list
- Mechanism of action annotations
- Clinical trial phase information
- Disease associations and evidence scores

---

## AI Research Assistant (RAG Chat)

### Starting a Conversation

1. Click the **chat icon** in the sidebar or press `Ctrl+/` to open the chat panel
2. Type your research question in natural language
3. The AI assistant responds using hybrid retrieval:
   - **Vector search** (Qdrant) for semantic similarity
   - **Keyword search** (Elasticsearch) for exact term matching
   - **Your proprietary data** is searched within your organization's boundary

### Features

- **Multi-turn conversations** - Full context preservation across messages
- **Streaming responses** - See the answer as it is generated (Server-Sent Events)
- **Citations** - Every factual claim includes source references (PMID, DOI, UniProt ID)
- **Confidence scoring** - The AI indicates its confidence level in each response
- **Conversation history** - Browse and resume previous conversations
- **Feedback** - Thumbs up/down on responses to improve quality over time

### Example Questions

- "What is the function of the BRCA1 protein and its role in DNA repair?"
- "Find all kinases in my uploaded dataset that interact with p53"
- "What are the known pathogenic variants in the CFTR gene?"
- "Summarize recent literature on CRISPR-Cas9 off-target effects"
- "Compare the binding affinity predictions for my drug candidates"

### Citation Format

The AI includes inline citations that link to original sources:
- **[PMID:12345678]** - PubMed article
- **[DOI:10.1234/example]** - Digital Object Identifier
- **[UniProt:P04637]** - UniProt protein entry
- **[ClinVar:VCV000012345]** - ClinVar variant record

---

## Research Workflows (Agentic AI)

### Creating a Workflow

1. Navigate to **Analyses** from the sidebar
2. Click **New Analysis**
3. Describe your research question in natural language
4. The Research Orchestrator agent will:
   - **Plan** - Break your question into research steps
   - **Route** - Assign each step to a specialized agent
   - **Execute** - Run all agents (in parallel where possible)
   - **Synthesize** - Combine results into a unified answer
5. Monitor progress via the real-time DAG visualization

### Agent DAG Visualization

The workflow view shows a directed acyclic graph (DAG) of agent execution:
- **Green nodes** - Completed steps
- **Blue nodes** - Currently executing
- **Gray nodes** - Pending
- **Red nodes** - Failed (with error details)
- **Edge arrows** show data flow between agents

### Human-in-the-Loop

For certain high-risk operations, the system will pause and request your approval:
- Variant pathogenicity scoring (affects clinical interpretation)
- Queries involving clinical, patient, or diagnostic terms
- Results with low confidence scores

You will see an approval dialog with the proposed action. Click **Approve** to continue or **Reject** to skip that step.

### Reasoning Transparency

Every workflow step includes:
- **Reasoning trace** - Why the agent chose specific tools and parameters
- **Confidence score** - How confident the AI is in each result
- **Citations** - Source references for every factual claim
- **Raw data** - Click "Show Details" to expand from AI summary to raw data

---

## Dataset Management

### Supported Formats

| Format | Extension | Description |
|--------|-----------|-------------|
| FASTA | `.fasta`, `.fa`, `.fna`, `.faa` | Protein or nucleotide sequences |
| VCF | `.vcf`, `.vcf.gz` | Variant Call Format |
| BAM | `.bam` | Binary Alignment Map |
| CSV/TSV | `.csv`, `.tsv` | Tabular data |
| PDF | `.pdf` | Literature and documents |

### Uploading Datasets

1. Navigate to **Datasets** from the sidebar
2. Click **Upload** or drag-and-drop files
3. The system:
   - Validates file format and integrity
   - Generates a presigned S3 URL for direct upload
   - Processes the file asynchronously (parsing, embedding generation, indexing)
4. Processing status is shown in real-time:
   - **Uploading** - File transfer in progress
   - **Processing** - Parsing and indexing
   - **Ready** - Available for analysis
   - **Error** - Processing failed (with details)

### Dataset Operations

- **Browse** - View dataset contents and metadata
- **Search** - Full-text search within dataset files
- **Delete** - Remove dataset and all associated embeddings
- **Share** - Available to all organization members automatically (RLS-enforced)

---

## Report Generation

### Creating a Report

1. Navigate to **Reports** from the sidebar
2. Click **New Report** or generate from a completed workflow
3. Choose a template:
   - **Default** - General research report
   - **Clinical** - Clinical interpretation format
   - **Publication** - Publication-ready with abstract, methods, results, discussion
4. The AI generates report sections with:
   - Provenance tracking for every factual claim
   - Embedded figures from analyses
   - Formatted citations and references

### Export Formats

| Format | Use Case |
|--------|----------|
| **PDF** | Formal reports, sharing with collaborators |
| **DOCX** | Editable reports for further revision |
| **Markdown** | Integration with lab notebooks and wikis |

### Quality Assurance

The report generation agent includes a quality check step that:
- Verifies all citations are valid and accessible
- Flags unsupported claims
- Scores overall report quality
- Highlights sections that may need human review

---

## Genomics Analysis

### Variant Analysis

- Upload VCF files with genomic variants
- Annotate variants with population frequency (gnomAD), pathogenicity (AlphaMissense, EVE), and clinical significance (ClinVar)
- Filter and prioritize variants by impact, frequency, and predicted effect

### Evo 2 Genomic Modeling

- DNA sequence analysis using the Evo 2 genomic foundation model
- Predict functional effects of non-coding variants
- Zero-shot variant effect prediction across the genome

---

## Protein Design

### De Novo Protein Design (ESM-3)

1. Navigate to **Protein Design** from the sidebar
2. Specify design constraints:
   - Target function or fold
   - Sequence length range
   - Required motifs or binding sites
3. The ESM-3 model generates novel sequences optimized for your constraints
4. Predicted structures are automatically generated for top candidates

---

## CRISPR Guide Design

1. Navigate to **CRISPR Design** from the sidebar
2. Enter a target gene or genomic region
3. The system designs guide RNAs with:
   - On-target efficiency scoring
   - Off-target analysis across the genome
   - Specificity optimization
4. Results include ranked guide candidates with predicted editing efficiency

---

## Single-Cell RNA-seq

1. Navigate to **scRNA-seq** from the sidebar
2. Upload single-cell expression data
3. The analysis pipeline includes:
   - Quality control and filtering
   - Normalization and dimensionality reduction
   - Clustering and cell type annotation
   - Differential gene expression
   - UMAP visualization

---

## Admin Console

Available to **Owner** and **Admin** roles.

### User Management

- Invite new members via email
- Assign and change roles (owner, admin, member, viewer)
- Remove team members
- View login history and activity

### Security Settings

- Configure SSO (SAML 2.0 or OpenID Connect)
- Set password policies (complexity, expiration, MFA requirements)
- Manage IP allowlists
- Review security audit logs

### Usage Analytics

- View organization-wide usage metrics
- Monitor compute consumption (CPU, GPU hours)
- Track credit balance and spending
- Export usage reports

### Compliance

- **HIPAA** - Enable PHI handling mode, configure encryption, manage BAA templates
- **HITRUST** - View compliance status across 72 CSF controls
- **SOC 2** - Access audit evidence and compliance reports
- **Audit Logs** - Browse immutable logs of all data access and user actions

---

## Billing and Subscriptions

### Managing Your Subscription

1. Navigate to **Admin > Billing**
2. View current plan, usage, and credit balance
3. Upgrade or downgrade your plan
4. Manage payment methods (via Stripe)

### Credit System

GPU-intensive operations consume credits:

| Operation | Credit Cost |
|-----------|-------------|
| BLAST search | 1 credit |
| ESMFold prediction | 5 credits |
| Chai-1 prediction | 20 credits |
| Boltz-2 prediction | 25 credits |
| Full research workflow | 50-200 credits |

Academic tier includes generous free credits. Paid tiers include monthly credit allocations with options to purchase additional credits.

---

## Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `Ctrl + /` | Toggle AI chat panel |
| `Ctrl + K` | Open command palette |
| `Ctrl + N` | New analysis |
| `Ctrl + U` | Upload dataset |
| `Ctrl + S` | Save current work |
| `Escape` | Close panels / dialogs |

---

## Getting Help

- **In-app chat**: Ask the AI assistant any question about the platform
- **Documentation**: Access the docs site from the help menu
- **Support**: Contact support@aimed.ai for technical assistance
- **Status**: Check platform status at status.aimed.ai
