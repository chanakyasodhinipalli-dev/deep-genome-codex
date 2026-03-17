import { Calendar, Clock, ArrowRight } from "lucide-react";

const TAG_COLORS: Record<string, string> = {
  Product: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300",
  Engineering: "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-300",
  "AI/ML": "bg-accent-100 text-accent-700 dark:bg-accent-900/30 dark:text-accent-300",
  Research: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300",
  Security: "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300",
};

const POSTS = [
  {
    slug: "introducing-deep-genome-research",
    title:
      "Introducing Deep Genome Research: AI-Native Bioinformatics for the Modern Lab",
    excerpt:
      "We are launching an AI-native platform that brings agentic orchestration and MCP-powered tool integration to genomic and proteomic research. Learn how Deep Genome Research modernizes the classic ExPASy portal for the era of large language models.",
    date: "2026-01-15",
    tag: "Product",
    readTime: "6 min read",
  },
  {
    slug: "mcp-servers-bioinformatics",
    title: "How MCP Servers Revolutionize Bioinformatics Tool Integration",
    excerpt:
      "Model Context Protocol servers give AI agents structured, secure access to BLAST, KEGG, Reactome, PDB, and proprietary databases. We explain the three-tier MCP architecture that makes Deep Genome Research uniquely powerful.",
    date: "2026-02-01",
    tag: "Engineering",
    readTime: "8 min read",
  },
  {
    slug: "agentic-ai-genomics",
    title: "Agentic AI in Genomics: From Query to Discovery in Minutes",
    excerpt:
      "Our seven specialized AI agents plan, execute, and iterate on complex research workflows. This post walks through how a single natural-language question triggers multi-step analysis across sequence, structure, and pathway tools.",
    date: "2026-02-15",
    tag: "AI/ML",
    readTime: "7 min read",
  },
  {
    slug: "rag-proprietary-genomic-data",
    title:
      "RAG Over Proprietary Genomic Data: Building Trust in AI-Generated Insights",
    excerpt:
      "Retrieval-augmented generation lets researchers query their own datasets with full citation transparency. We detail how hybrid BM25 plus vector search ensures accurate, traceable answers without data leakage across tenants.",
    date: "2026-03-01",
    tag: "AI/ML",
    readTime: "9 min read",
  },
  {
    slug: "structure-prediction-comparison",
    title:
      "Structure Prediction at Scale: Chai-1, Boltz-2, and ESMFold Compared",
    excerpt:
      "We benchmark three leading structure prediction models on accuracy, speed, and GPU requirements. Learn which model excels for single-chain monomers, multi-chain complexes, and large-scale proteome screens.",
    date: "2026-03-10",
    tag: "Research",
    readTime: "10 min read",
  },
  {
    slug: "enterprise-security-soc2-hipaa",
    title:
      "SOC 2 Type II and HIPAA: How We Built Enterprise-Grade Security from Day One",
    excerpt:
      "Security is not an afterthought at AI.MeD. This post covers our multi-tenant isolation with row-level security, end-to-end encryption, audit logging, and the compliance certifications that enterprise customers require.",
    date: "2026-03-15",
    tag: "Security",
    readTime: "7 min read",
  },
];

export default function BlogPage() {
  return (
    <div className="mx-auto max-w-6xl px-6 py-12 lg:px-12">
      <div className="mb-12">
        <h1 className="text-4xl font-extrabold tracking-tight text-[var(--dgr-text)]">
          Blog
        </h1>
        <p className="mt-3 text-lg text-[var(--dgr-text-secondary)]">
          Insights on AI-native bioinformatics, agentic orchestration, and
          computational biology from the AI.MeD Research Team.
        </p>
      </div>

      <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-3">
        {POSTS.map((post) => (
          <a
            key={post.slug}
            href={`/blog/${post.slug}`}
            className="group flex flex-col overflow-hidden rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] transition-all hover:border-accent-300 hover:shadow-lg"
          >
            {/* Colored top bar by tag */}
            <div
              className={`h-1.5 ${
                post.tag === "Product"
                  ? "bg-blue-500"
                  : post.tag === "Engineering"
                  ? "bg-purple-500"
                  : post.tag === "AI/ML"
                  ? "bg-accent-500"
                  : post.tag === "Research"
                  ? "bg-emerald-500"
                  : "bg-red-500"
              }`}
            />

            <div className="flex flex-1 flex-col p-6">
              <div className="flex items-center gap-3">
                <span
                  className={`rounded-full px-3 py-1 text-xs font-semibold ${
                    TAG_COLORS[post.tag] || ""
                  }`}
                >
                  {post.tag}
                </span>
              </div>

              <h2 className="mt-4 text-lg font-bold leading-snug text-[var(--dgr-text)] group-hover:text-accent-600 dark:group-hover:text-accent-400">
                {post.title}
              </h2>

              <p className="mt-3 flex-1 text-sm leading-relaxed text-[var(--dgr-text-secondary)]">
                {post.excerpt}
              </p>

              <div className="mt-5 flex items-center justify-between border-t border-[var(--dgr-border)] pt-4">
                <div className="flex items-center gap-4 text-xs text-[var(--dgr-text-secondary)]">
                  <span className="flex items-center gap-1">
                    <Calendar className="h-3.5 w-3.5" />
                    {new Date(post.date).toLocaleDateString("en-US", {
                      month: "short",
                      day: "numeric",
                      year: "numeric",
                    })}
                  </span>
                  <span className="flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5" />
                    {post.readTime}
                  </span>
                </div>
                <ArrowRight className="h-4 w-4 text-[var(--dgr-text-secondary)] transition-transform group-hover:translate-x-1 group-hover:text-accent-500" />
              </div>
            </div>
          </a>
        ))}
      </div>
    </div>
  );
}
