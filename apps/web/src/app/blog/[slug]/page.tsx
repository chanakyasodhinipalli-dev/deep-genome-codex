import { notFound } from "next/navigation";
import { Calendar, Clock, ArrowLeft, Share2, Linkedin, Twitter } from "lucide-react";

interface BlogPost {
  slug: string;
  title: string;
  date: string;
  tag: string;
  readTime: string;
  author: string;
  content: string;
  relatedSlugs: string[];
}

const POSTS: Record<string, BlogPost> = {
  "introducing-deep-genome-research": {
    slug: "introducing-deep-genome-research",
    title: "Introducing Deep Genome Research: AI-Native Bioinformatics for the Modern Lab",
    date: "2026-01-15",
    tag: "Product",
    readTime: "6 min read",
    author: "AI.MeD Research Team",
    relatedSlugs: ["mcp-servers-bioinformatics", "agentic-ai-genomics"],
    content: `## The Problem with Current Bioinformatics Workflows

For decades, bioinformatics research has relied on a fragmented ecosystem of command-line tools, web portals, and custom scripts. A typical researcher analyzing a set of gene variants might open BLAST in one browser tab, UniProt in another, navigate to KEGG for pathway data, download PDB structures, and then stitch together results in a Jupyter notebook. Each tool has its own interface, authentication, and data format. The cognitive overhead is immense, and the integration burden falls entirely on the researcher.

The ExPASy portal, launched in 1993, was a revolutionary attempt to centralize bioinformatics resources. But the field has outgrown static web portals. Modern research demands real-time analysis across terabyte-scale datasets, integration of proprietary and public data, and the ability to iterate on hypotheses in minutes rather than days.

## What Deep Genome Research Does Differently

Deep Genome Research is an AI-native bioinformatics platform built from the ground up around three core principles: agentic AI orchestration, Model Context Protocol (MCP) integration, and retrieval-augmented generation over proprietary data.

Instead of manually visiting dozens of tools, researchers describe their question in natural language. Our seven specialized AI agents decompose the query into sub-tasks, select the appropriate bioinformatics tools via MCP servers, execute analyses in parallel, and synthesize results into a coherent answer with full citations and reasoning traces.

## Seven Specialized Agents

Each agent is optimized for a specific domain of computational biology. The Research Orchestrator coordinates the overall workflow using LangGraph, a stateful orchestration framework with PostgreSQL checkpointing. The Sequence Analysis agent handles BLAST searches, multiple sequence alignment, and motif discovery. The Structure Prediction agent runs Chai-1, Boltz-2, or ESMFold depending on the complexity of the target. Pathway Analysis maps genes to KEGG and Reactome pathways. Literature Mining retrieves and summarizes relevant publications from PubMed and bioRxiv. Variant Effect predicts the functional impact of mutations using AlphaMissense and EVE. Finally, the Report Generation agent compiles everything into publication-ready output.

## MCP as the Connective Tissue

Model Context Protocol is what makes this architecture possible. Every bioinformatics tool, whether it is BLAST, InterProScan, or a customer's proprietary variant database, is wrapped in an MCP server that exposes structured tool definitions. Agents discover available tools at runtime, understand their input and output schemas, and invoke them with proper authentication and tenant isolation. This eliminates brittle API integrations and makes the platform extensible by design.

## Security and Compliance

We built enterprise-grade security from day one. Multi-tenant isolation is enforced through PostgreSQL row-level security policies. All data is encrypted at rest and in transit. Comprehensive audit logging tracks every query, tool invocation, and data access. We have achieved SOC 2 Type II certification and maintain HIPAA compliance for clinical genomics use cases.

## What Comes Next

Deep Genome Research is available today for early-access partners. Over the coming months, we will expand our MCP server library, add support for long-read sequencing data from PacBio and Oxford Nanopore, and introduce collaborative workspaces for multi-site research teams. We are building the platform we wish existed when we were at the bench ourselves.`,
  },

  "mcp-servers-bioinformatics": {
    slug: "mcp-servers-bioinformatics",
    title: "How MCP Servers Revolutionize Bioinformatics Tool Integration",
    date: "2026-02-01",
    tag: "Engineering",
    readTime: "8 min read",
    author: "AI.MeD Research Team",
    relatedSlugs: ["introducing-deep-genome-research", "agentic-ai-genomics"],
    content: `## The Integration Problem in Bioinformatics

Every bioinformatics platform faces the same challenge: how do you give users access to hundreds of specialized tools without building hundreds of custom integrations? Traditional approaches use REST API wrappers, Galaxy-style workflow engines, or direct command-line execution. Each has serious limitations. REST wrappers are fragile and require constant maintenance. Workflow engines are powerful but rigid. Command-line execution raises security and scalability concerns.

Model Context Protocol (MCP) offers a fundamentally different approach. Originally designed for giving large language models structured access to external tools, MCP turns out to be an ideal abstraction layer for bioinformatics tool integration.

## The Three-Tier MCP Architecture

Deep Genome Research organizes MCP servers into three tiers, each serving a distinct purpose.

**Tier 1: Bioinformatics Tool Servers.** These wrap established computational biology tools like BLAST, HMMER, InterProScan, Clustal Omega, and MAFFT. Each server exposes the tool's capabilities as structured function definitions with typed parameters and return schemas. When the Sequence Analysis agent needs to run a BLAST search, it discovers the BLAST MCP server, reads its tool schema, constructs the appropriate parameters, and invokes the search. The server handles execution, output parsing, and error recovery internally.

**Tier 2: Database Access Servers.** These provide structured access to public biological databases: UniProt for protein annotation, PDB for 3D structures, KEGG and Reactome for pathways, ClinVar for clinical variants, PubMed for literature. Rather than scraping web pages or managing API keys, agents query these databases through MCP servers that handle pagination, rate limiting, and response normalization.

**Tier 3: Proprietary Data Vault Servers.** This tier is unique to Deep Genome Research. Each customer's proprietary datasets, whether they are unpublished sequences, internal variant databases, or experimental results, are accessible only through tenant-scoped MCP servers. These servers enforce row-level security, ensure data never crosses tenant boundaries, and provide the same structured interface that agents use for public databases.

## How MCP Discovery Works

When an agent begins a task, it queries the MCP registry to discover available servers. The registry returns a list of servers the current tenant has access to, along with their tool definitions. The agent's planning step uses these definitions to select the optimal combination of tools for the research question. This discovery mechanism means new tools can be added to the platform without modifying any agent code.

## Performance and Caching

MCP servers in Deep Genome Research implement intelligent caching at multiple levels. Frequently requested database queries are cached in Redis with tenant-aware keys. Computationally expensive operations like BLAST searches against large databases are cached with content-addressable hashes of the input parameters. This means that if two researchers in the same organization run similar BLAST searches, the second query returns instantly from cache.

## Building Custom MCP Servers

Enterprise customers can deploy custom MCP servers for their proprietary tools. We provide a Python SDK and a server template that handles authentication, logging, and health checks. A typical custom MCP server can be built in under a day, wrapping any tool that accepts structured input and produces structured output.

## The Competitive Advantage

No other bioinformatics platform uses MCP for tool integration. Traditional platforms either lock users into a fixed set of tools or require complex workflow definition languages. MCP gives Deep Genome Research the flexibility of a platform marketplace with the coherence of a tightly integrated product. Agents compose tools naturally, the way a skilled bioinformatician would, but at machine speed and scale.`,
  },

  "agentic-ai-genomics": {
    slug: "agentic-ai-genomics",
    title: "Agentic AI in Genomics: From Query to Discovery in Minutes",
    date: "2026-02-15",
    tag: "AI/ML",
    readTime: "7 min read",
    author: "AI.MeD Research Team",
    relatedSlugs: ["mcp-servers-bioinformatics", "rag-proprietary-genomic-data"],
    content: `## Beyond Chatbots: Agentic AI

The first wave of AI in bioinformatics brought chatbots that could answer questions about biology. The second wave brings agents that can actually do biology. The distinction is critical. A chatbot retrieves and summarizes information. An agent plans a research strategy, selects and invokes computational tools, evaluates intermediate results, adjusts its approach based on findings, and delivers a comprehensive analysis.

Deep Genome Research deploys seven specialized agents built on LangGraph, a stateful orchestration framework that supports complex multi-step workflows with branching, looping, and human-in-the-loop intervention points.

## Anatomy of an Agentic Workflow

Consider a researcher who asks: "What is the likely functional impact of the BRAF V600E mutation on downstream signaling, and are there any approved kinase inhibitors targeting this variant?"

The Research Orchestrator decomposes this into sub-tasks and delegates them to specialized agents. The Sequence Analysis agent retrieves the BRAF protein sequence from UniProt and identifies the mutation site within the kinase domain. The Structure Prediction agent generates a 3D model of both wild-type and mutant BRAF using Chai-1, highlighting the structural perturbation caused by the valine-to-glutamate substitution. The Variant Effect agent queries AlphaMissense and EVE to quantify the predicted pathogenicity score.

In parallel, the Pathway Analysis agent maps BRAF to the RAS-RAF-MEK-ERK signaling cascade in KEGG, identifies downstream targets, and queries the STRING protein interaction network for affected binding partners. The Literature Mining agent searches PubMed for recent publications on BRAF V600E, focusing on clinical trial results and resistance mechanisms. It uses hybrid retrieval, combining BM25 keyword search with dense vector embeddings, to find the most relevant papers.

## Stateful Orchestration with LangGraph

LangGraph provides the coordination layer that makes multi-agent workflows reliable. Each workflow is represented as a directed graph where nodes are agent actions and edges are conditional transitions. State is checkpointed to PostgreSQL after every step, which means workflows can be paused, resumed, or recovered after failures.

The orchestrator-worker pattern is central to our architecture. The Research Orchestrator acts as a supervisor, evaluating intermediate results and deciding whether to proceed, retry with different parameters, or request additional analysis. For example, if the Structure Prediction agent returns a low-confidence model, the orchestrator may decide to run an alternative prediction engine or request manual review.

## Transparent Reasoning

Every step in an agentic workflow produces a reasoning trace that is visible to the researcher. When the Variant Effect agent predicts that BRAF V600E is pathogenic with high confidence, the trace shows which models were consulted, what their individual scores were, how the consensus was computed, and which training data the models were exposed to. This transparency is essential for scientific reproducibility.

## Speed and Parallelism

Traditional manual analysis of a question like the BRAF example might take a researcher several hours to a full day. The agentic workflow completes in two to five minutes, depending on the complexity of intermediate results and whether structure prediction is required. Agents execute independent sub-tasks in parallel, and MCP server caching eliminates redundant computation.

## Human-in-the-Loop

Agentic AI does not replace researcher judgment. At configurable checkpoints, the system can pause and request confirmation before proceeding. Researchers can redirect agents, add constraints, or inject domain knowledge at any point. The goal is augmented intelligence: AI handles the mechanical work of tool invocation and data integration, while the researcher focuses on hypothesis formulation and interpretation.`,
  },

  "rag-proprietary-genomic-data": {
    slug: "rag-proprietary-genomic-data",
    title: "RAG Over Proprietary Genomic Data: Building Trust in AI-Generated Insights",
    date: "2026-03-01",
    tag: "AI/ML",
    readTime: "9 min read",
    author: "AI.MeD Research Team",
    relatedSlugs: ["agentic-ai-genomics", "enterprise-security-soc2-hipaa"],
    content: `## The Trust Problem in AI for Science

When a large language model generates an answer about a protein's function or a variant's pathogenicity, how does the researcher know the answer is correct? LLMs are trained on broad corpora and can produce plausible-sounding but factually incorrect statements, a phenomenon known as hallucination. In clinical and research settings, this is unacceptable.

Retrieval-augmented generation (RAG) addresses this problem by grounding LLM responses in retrieved evidence. Instead of relying solely on parametric knowledge, the model first retrieves relevant documents from a curated knowledge base, then generates an answer that cites specific sources. The researcher can verify every claim by examining the retrieved passages.

## Hybrid Retrieval: BM25 Meets Dense Vectors

Deep Genome Research implements a hybrid retrieval pipeline that combines two complementary search strategies. BM25 keyword search, powered by Elasticsearch, excels at finding documents that contain specific gene names, protein identifiers, or technical terms. Dense vector search, powered by Qdrant with ESM-2 and DNABERT-2 embeddings, captures semantic similarity and finds relevant documents even when terminology differs.

For a query like "What proteins interact with the BRCA1 RING domain?", BM25 retrieves documents containing the exact terms "BRCA1" and "RING domain." Vector search additionally retrieves papers that discuss "BRCA1-BARD1 heterodimer" or "E3 ubiquitin ligase complex" even if they do not explicitly mention "RING domain." The fusion of both result sets, using reciprocal rank fusion, produces a more comprehensive and relevant set of source documents.

## Tenant-Isolated Retrieval

The most critical design decision in our RAG pipeline is tenant isolation. Every document, embedding, and index is scoped to a specific tenant. When a researcher queries the chatbot, retrieval operates exclusively within their organization's data boundary. A pharmaceutical company's proprietary compound screening data is never exposed to another tenant's queries, even at the embedding level.

This isolation is enforced at multiple layers. Qdrant collections are partitioned by tenant ID. Elasticsearch indices use filtered aliases. The MCP data vault servers that feed documents into the RAG pipeline apply row-level security before any data reaches the embedding stage.

## Chunking Strategies for Biological Data

Biological documents require specialized chunking strategies. A research paper is chunked by section, preserving the relationship between methods and results. Protein database entries are chunked by annotation field, keeping functional annotations, structural features, and literature references as separate retrievable units. VCF files are chunked by variant, with each chunk including the variant's genomic context, quality metrics, and any linked annotations.

We use overlapping chunks with a sliding window to prevent information loss at chunk boundaries. For sequence data, we maintain a minimum context of 500 base pairs or 150 amino acids around any feature of interest.

## Citation and Provenance

Every RAG-generated answer in Deep Genome Research includes inline citations that link back to the specific chunks used to generate the response. Citations include the source document, the relevant passage, a relevance score, and metadata such as publication date, journal, and author list. Researchers can click any citation to view the full source document in context.

This provenance chain extends to computational results as well. When the Sequence Analysis agent reports a BLAST hit, the citation includes the database version, search parameters, E-value, and alignment. When the Structure Prediction agent reports a confidence score, the citation includes the model version, input features, and per-residue quality metrics.

## Continuous Knowledge Updates

The RAG knowledge base is not static. Automated pipelines ingest new publications from PubMed daily, update protein annotations from UniProt monthly, and synchronize pathway databases quarterly. Customer data uploads are indexed within minutes. Embedding models are periodically re-trained on domain-specific corpora to improve retrieval quality.

## Measuring RAG Quality

We continuously evaluate our RAG pipeline using three metrics: retrieval precision (are the retrieved documents relevant?), answer faithfulness (is the generated answer supported by the retrieved documents?), and answer completeness (does the answer address all aspects of the query?). These metrics are computed automatically on a curated evaluation set and reported in our internal quality dashboard.`,
  },

  "structure-prediction-comparison": {
    slug: "structure-prediction-comparison",
    title: "Structure Prediction at Scale: Chai-1, Boltz-2, and ESMFold Compared",
    date: "2026-03-10",
    tag: "Research",
    readTime: "10 min read",
    author: "AI.MeD Research Team",
    relatedSlugs: ["agentic-ai-genomics", "introducing-deep-genome-research"],
    content: `## The Democratization of Structure Prediction

The release of AlphaFold2 in 2021 transformed structural biology. For the first time, computational methods could predict protein structures with experimental accuracy for a large fraction of protein families. Since then, a new generation of models has emerged, each optimizing for different trade-offs between accuracy, speed, and capability. Deep Genome Research integrates three leading models: Chai-1, Boltz-2, and ESMFold.

## Chai-1: Multi-Chain Complex Prediction

Chai-1 is a diffusion-based structure prediction model that excels at predicting multi-chain protein complexes and protein-ligand interactions. Unlike AlphaFold2, which was primarily designed for single-chain prediction, Chai-1 natively handles heteromeric complexes, antibody-antigen interactions, and protein-small molecule binding poses.

In our benchmarks on the CASP16 multimer targets, Chai-1 achieved a median DockQ score of 0.72, outperforming AlphaFold-Multimer by a significant margin on targets involving flexible interfaces. The model is particularly strong on antibody-antigen complexes, where its diffusion-based sampling captures the conformational diversity of CDR loops.

The trade-off is computational cost. Chai-1 requires approximately 2 to 5 minutes per prediction on an A100 GPU for a typical heterodimer, compared to under a minute for single-chain models. For large-scale screens, this cost can be prohibitive without GPU cluster access.

## Boltz-2: Speed at Scale

Boltz-2 represents the latest generation of structure prediction models optimized for throughput. Built on an efficient transformer architecture with flash attention and mixed-precision inference, Boltz-2 can predict the structure of a 500-residue protein in under 10 seconds on an A100 GPU.

Accuracy is competitive with AlphaFold2 on single-chain predictions. On the CAMEO benchmark (monthly blind predictions), Boltz-2 achieves a median GDT-TS of 82.4, compared to AlphaFold2's 84.1. The small accuracy gap is more than compensated by the 20-fold speed improvement for applications requiring high-throughput screening.

We find Boltz-2 particularly valuable for two use cases: proteome-scale structure prediction (predicting structures for all proteins in an organism) and iterative design workflows where researchers need rapid feedback on mutant structures.

## ESMFold: Single-Sequence Prediction

ESMFold takes a fundamentally different approach. Rather than relying on multiple sequence alignments (MSAs), which require searching large sequence databases, ESMFold predicts structure directly from a single protein sequence using the ESM-2 protein language model. This eliminates the MSA computation step, which is often the bottleneck in traditional structure prediction pipelines.

The result is remarkable speed: ESMFold produces a structure prediction in under one second for most proteins. Accuracy is lower than MSA-based methods, with a median GDT-TS of 76.3 on CAMEO targets, but the model excels on well-studied protein families where the language model's training data provides sufficient evolutionary context.

ESMFold is our default choice for rapid triage: when a researcher uploads a novel sequence, ESMFold provides an instant structural overview. If higher accuracy is needed, the system automatically escalates to Boltz-2 or Chai-1.

## Integrated Quality Assessment

Deep Genome Research does not simply return a predicted structure. Every prediction includes per-residue confidence scores (pLDDT), predicted alignment error maps (PAE), and a global quality assessment. The Structure Prediction agent automatically flags regions with low confidence and suggests whether experimental validation, such as cryo-EM or X-ray crystallography, is warranted.

For multi-chain predictions, we additionally compute interface quality scores (ipTM) and identify potentially disordered regions that may not adopt a stable structure. These quality metrics are displayed interactively in the Mol* 3D viewer, with color-coded residues indicating prediction confidence.

## Model Selection Logic

The Structure Prediction agent uses a decision tree to select the optimal model for each prediction request. Single-chain proteins under 800 residues default to Boltz-2. Multi-chain complexes and protein-ligand interactions route to Chai-1. Rapid triage and batch predictions use ESMFold. Researchers can override this selection and specify a model directly.

All three models are served through NVIDIA Triton Inference Server on A100 or H100 GPU nodes, with automatic batching and load balancing. The serving infrastructure scales horizontally based on queue depth, ensuring consistent latency even during peak usage.`,
  },

  "enterprise-security-soc2-hipaa": {
    slug: "enterprise-security-soc2-hipaa",
    title: "SOC 2 Type II and HIPAA: How We Built Enterprise-Grade Security from Day One",
    date: "2026-03-15",
    tag: "Security",
    readTime: "7 min read",
    author: "AI.MeD Research Team",
    relatedSlugs: ["rag-proprietary-genomic-data", "introducing-deep-genome-research"],
    content: `## Security as a Foundation, Not a Feature

When we started building Deep Genome Research, we made a deliberate decision: security and compliance would be architectural foundations, not features bolted on after launch. In bioinformatics, the data is inherently sensitive. Genomic sequences can identify individuals. Clinical variant data is protected health information under HIPAA. Pharmaceutical companies' proprietary compound data represents billions of dollars in R&D investment.

Building security from day one means every design decision, from database schema to API design to agent orchestration, incorporates security constraints as first-class requirements.

## Multi-Tenant Isolation with Row-Level Security

Deep Genome Research is a multi-tenant SaaS platform where each customer's data must be completely isolated from every other customer's data. We enforce this isolation at the database level using PostgreSQL row-level security (RLS) policies.

Every table that contains tenant-specific data includes a tenant_id column. RLS policies ensure that any query, regardless of how it is constructed, can only access rows belonging to the current tenant. The tenant context is set at the database connection level based on the authenticated user's JWT claims, making it impossible for application-level bugs to leak data across tenants.

This approach is more robust than application-level filtering. Even if a developer accidentally writes a query without a WHERE clause on tenant_id, the RLS policy silently filters results to the current tenant. We verify this with automated penetration tests that attempt cross-tenant data access through every API endpoint.

## Encryption at Every Layer

Data is encrypted at rest using AES-256 encryption on all storage volumes, including PostgreSQL databases, Qdrant vector stores, Elasticsearch indices, and file storage. Encryption keys are managed through AWS KMS with automatic key rotation every 90 days.

Data in transit is encrypted using TLS 1.3 for all external communications and mTLS for internal service-to-service communication within the Kubernetes cluster. gRPC channels between microservices use channel-level encryption with certificate-based authentication.

For particularly sensitive data, such as clinical genomic sequences, we offer customer-managed encryption keys (CMEK) where the customer retains control of the encryption key and can revoke platform access at any time.

## Audit Logging and Compliance

Every action in Deep Genome Research generates an immutable audit log entry. This includes user authentication events, data uploads, query execution, agent tool invocations, and administrative actions. Audit logs are stored in a tamper-evident append-only database with cryptographic chaining to detect any modification.

For HIPAA compliance, we maintain detailed access logs for all protected health information, including who accessed what data, when, and for what purpose. These logs are retained for seven years and are available to customers for their own compliance reporting.

Our SOC 2 Type II certification covers all five trust service criteria: security, availability, processing integrity, confidentiality, and privacy. The audit was conducted by an independent third-party firm and verified our controls over a twelve-month observation period.

## Network Security and Infrastructure

The platform runs on Amazon EKS with a defense-in-depth network architecture. Each microservice runs in its own namespace with network policies that restrict communication to explicitly allowed paths. The API gateway enforces rate limiting, request validation, and DDoS protection.

Container images are scanned for vulnerabilities on every build. Dependencies are monitored continuously for known CVEs. Infrastructure is defined as code using Terraform, with all changes reviewed through pull requests and applied through automated GitOps pipelines.

## ISO 27001 and Beyond

In addition to SOC 2 Type II and HIPAA, we maintain ISO 27001 certification for our information security management system. Our security team conducts quarterly penetration tests, annual red team exercises, and maintains a responsible disclosure program for external security researchers. We publish a transparency report annually detailing the number and nature of security incidents, data requests from authorities, and improvements made to our security posture.`,
  },
};

function getRelatedPosts(slugs: string[]) {
  return slugs
    .map((s) => POSTS[s])
    .filter(Boolean)
    .map((p) => ({
      slug: p.slug,
      title: p.title,
      tag: p.tag,
      date: p.date,
    }));
}

const TAG_COLORS: Record<string, string> = {
  Product: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300",
  Engineering: "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-300",
  "AI/ML": "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-300",
  Research: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300",
  Security: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300",
};

export function generateStaticParams() {
  return Object.keys(POSTS).map((slug) => ({ slug }));
}

export default async function BlogPostPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const post = POSTS[slug];

  if (!post) {
    notFound();
  }

  const related = getRelatedPosts(post.relatedSlugs);

  // Convert markdown-like content to HTML sections
  const sections = post.content.split("\n\n").map((block, idx) => {
    if (block.startsWith("## ")) {
      return (
        <h2
          key={idx}
          className="mb-4 mt-10 text-2xl font-bold text-[var(--dgr-text)]"
        >
          {block.replace("## ", "")}
        </h2>
      );
    }
    if (block.startsWith("**") && block.includes(".**")) {
      // Bold-start paragraph (like "**Tier 1: ...**")
      const parts = block.split("**");
      return (
        <p
          key={idx}
          className="mb-4 text-base leading-relaxed text-[var(--dgr-text-secondary)]"
        >
          {parts.map((part, i) =>
            i % 2 === 1 ? (
              <strong key={i} className="text-[var(--dgr-text)]">
                {part}
              </strong>
            ) : (
              <span key={i}>{part}</span>
            )
          )}
        </p>
      );
    }
    return (
      <p
        key={idx}
        className="mb-4 text-base leading-relaxed text-[var(--dgr-text-secondary)]"
      >
        {block}
      </p>
    );
  });

  return (
    <div className="mx-auto max-w-3xl px-6 py-12 lg:px-12">
      {/* Back link */}
      <a
        href="/blog"
        className="mb-8 inline-flex items-center gap-2 text-sm text-[var(--dgr-text-secondary)] transition-colors hover:text-accent-500"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Blog
      </a>

      {/* Meta */}
      <div className="mb-6 flex flex-wrap items-center gap-4">
        <span
          className={`rounded-full px-3 py-1 text-xs font-semibold ${
            TAG_COLORS[post.tag] || ""
          }`}
        >
          {post.tag}
        </span>
        <span className="flex items-center gap-1 text-sm text-[var(--dgr-text-secondary)]">
          <Calendar className="h-4 w-4" />
          {new Date(post.date).toLocaleDateString("en-US", {
            month: "long",
            day: "numeric",
            year: "numeric",
          })}
        </span>
        <span className="flex items-center gap-1 text-sm text-[var(--dgr-text-secondary)]">
          <Clock className="h-4 w-4" />
          {post.readTime}
        </span>
      </div>

      {/* Title */}
      <h1 className="text-3xl font-extrabold leading-tight tracking-tight text-[var(--dgr-text)] sm:text-4xl">
        {post.title}
      </h1>

      {/* Author */}
      <div className="mt-6 flex items-center gap-3 border-b border-[var(--dgr-border)] pb-8">
        <div className="flex h-10 w-10 items-center justify-center rounded-full bg-accent-100 text-sm font-bold text-accent-700 dark:bg-accent-900/30 dark:text-accent-300">
          AM
        </div>
        <div>
          <p className="text-sm font-semibold text-[var(--dgr-text)]">
            {post.author}
          </p>
          <p className="text-xs text-[var(--dgr-text-secondary)]">
            AI.MeD Technologies
          </p>
        </div>
      </div>

      {/* Content */}
      <article className="mt-8">{sections}</article>

      {/* Share */}
      <div className="mt-12 flex items-center gap-4 border-t border-[var(--dgr-border)] pt-8">
        <span className="flex items-center gap-2 text-sm font-medium text-[var(--dgr-text)]">
          <Share2 className="h-4 w-4" />
          Share this article
        </span>
        <a
          href={`https://twitter.com/intent/tweet?text=${encodeURIComponent(post.title)}&url=${encodeURIComponent(`https://deepgenome.ai/blog/${post.slug}`)}`}
          target="_blank"
          rel="noopener noreferrer"
          className="flex h-9 w-9 items-center justify-center rounded-lg border border-[var(--dgr-border)] text-[var(--dgr-text-secondary)] transition-colors hover:bg-[var(--dgr-bg-secondary)] hover:text-[var(--dgr-text)]"
        >
          <Twitter className="h-4 w-4" />
        </a>
        <a
          href={`https://www.linkedin.com/sharing/share-offsite/?url=${encodeURIComponent(`https://deepgenome.ai/blog/${post.slug}`)}`}
          target="_blank"
          rel="noopener noreferrer"
          className="flex h-9 w-9 items-center justify-center rounded-lg border border-[var(--dgr-border)] text-[var(--dgr-text-secondary)] transition-colors hover:bg-[var(--dgr-bg-secondary)] hover:text-[var(--dgr-text)]"
        >
          <Linkedin className="h-4 w-4" />
        </a>
      </div>

      {/* Related posts */}
      {related.length > 0 && (
        <div className="mt-12 border-t border-[var(--dgr-border)] pt-8">
          <h3 className="mb-6 text-xl font-bold text-[var(--dgr-text)]">
            Related Articles
          </h3>
          <div className="grid gap-4 sm:grid-cols-2">
            {related.map((rp) => (
              <a
                key={rp.slug}
                href={`/blog/${rp.slug}`}
                className="group rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5 transition-all hover:border-accent-300"
              >
                <span
                  className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                    TAG_COLORS[rp.tag] || ""
                  }`}
                >
                  {rp.tag}
                </span>
                <h4 className="mt-3 text-sm font-bold leading-snug text-[var(--dgr-text)] group-hover:text-accent-600 dark:group-hover:text-accent-400">
                  {rp.title}
                </h4>
                <p className="mt-2 text-xs text-[var(--dgr-text-secondary)]">
                  {new Date(rp.date).toLocaleDateString("en-US", {
                    month: "short",
                    day: "numeric",
                    year: "numeric",
                  })}
                </p>
              </a>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
