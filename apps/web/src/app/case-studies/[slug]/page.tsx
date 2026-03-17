import { notFound } from "next/navigation";
import { ArrowLeft, ArrowRight, Quote } from "lucide-react";

interface CaseStudy {
  slug: string;
  company: string;
  initial: string;
  color: string;
  industry: string;
  headline: string;
  challenge: string[];
  solution: string[];
  results: { metric: string; value: string }[];
  quote: { text: string; author: string; title: string };
}

const CASE_STUDIES: Record<string, CaseStudy> = {
  "dharma-therapeutics-kinase-inhibitor": {
    slug: "dharma-therapeutics-kinase-inhibitor",
    company: "Dharma Therapeutics",
    initial: "D",
    color: "bg-blue-500",
    industry: "Drug Discovery",
    headline: "Accelerating Kinase Inhibitor Discovery at Dharma Therapeutics",
    challenge: [
      "Dharma Therapeutics is a mid-stage biotech company focused on developing next-generation kinase inhibitors for oncology indications. Their computational biology team of eight scientists was responsible for target validation, hit identification, and lead optimization across three active drug programs.",
      "The core bottleneck was structural analysis. For each kinase target, the team needed to predict the 3D structure of the protein in complex with candidate compounds, assess binding affinity, map the active site architecture, and compare conformational states across wild-type and mutant variants. This process involved manually running AlphaFold predictions, downloading PDB structures, performing molecular docking with AutoDock Vina, and integrating results with pathway data from KEGG and Reactome.",
      "Each analysis cycle took between one and three weeks, depending on the complexity of the target. With three concurrent programs, the computational biology team was perpetually bottlenecked, delaying medicinal chemistry decisions and extending the overall timeline to IND filing.",
    ],
    solution: [
      "Dharma deployed Deep Genome Research across their computational biology team. The Structure Prediction agent replaced their manual AlphaFold workflow, automatically selecting between Chai-1 for complex prediction and Boltz-2 for rapid single-chain structures. Chai-1's native support for protein-ligand interactions eliminated the separate molecular docking step entirely.",
      "The Pathway Analysis agent provided immediate context for each kinase target by mapping it to relevant signaling cascades, identifying downstream effectors, and flagging known resistance mutations. This context, which previously required hours of manual database queries, was generated in seconds through MCP server integration with KEGG, Reactome, and STRING.",
      "The Research Orchestrator coordinated multi-step workflows that combined structure prediction, variant effect analysis, and literature mining into a single automated pipeline. Scientists submitted a target protein and a set of candidate compounds, and the system returned a ranked list of binding predictions with structural rationale, pathway context, and supporting literature references.",
      "The RAG-powered chatbot allowed scientists to query their accumulated analysis results using natural language. Questions like 'Which of our CDK4 inhibitor candidates showed the best predicted binding to the gatekeeper mutant?' returned specific answers grounded in the team's own computational data.",
    ],
    results: [
      { metric: "Analysis cycle time", value: "Reduced from 1-3 weeks to 2-4 hours (85% faster)" },
      { metric: "Candidate compounds evaluated", value: "3x more candidates screened per program per quarter" },
      { metric: "Time to IND filing", value: "4 months saved across the lead oncology program" },
      { metric: "Computational biology FTE efficiency", value: "Each scientist handles 2x more active programs" },
      { metric: "Structure prediction accuracy", value: "Chai-1 predictions within 1.2 angstrom RMSD of experimental structures" },
    ],
    quote: {
      text: "Deep Genome Research transformed our computational workflow from a bottleneck into a competitive advantage. We are now running structural analyses that would have taken our team weeks in a single afternoon. The ability to ask questions against our own accumulated data through the RAG chatbot has fundamentally changed how we make decisions.",
      author: "Dr. Meera Krishnamurthy",
      title: "VP Computational Biology, Dharma Therapeutics",
    },
  },

  "aiims-delhi-rare-disease": {
    slug: "aiims-delhi-rare-disease",
    company: "AIIMS Delhi",
    initial: "A",
    color: "bg-emerald-500",
    industry: "Academic / Clinical",
    headline: "Multi-Omics Integration for Rare Disease Research at AIIMS Delhi",
    challenge: [
      "The Department of Medical Genetics at AIIMS Delhi runs one of India's largest rare disease genomics programs, analyzing whole-exome sequencing (WES) data for patients with suspected genetic disorders. The team receives approximately 200 new cases per month, each requiring variant calling, annotation, filtering, and clinical interpretation.",
      "The diagnostic odyssey for rare disease patients is notoriously long. Many patients wait years for a molecular diagnosis. The key challenge is that each exome contains approximately 50,000 to 70,000 variants, of which only one or two are likely causative. Identifying the pathogenic variant requires integrating information from variant databases (ClinVar, HGMD), population frequency databases (gnomAD), protein structure predictions, and published case reports.",
      "The existing workflow relied on a combination of commercial variant annotation software, manual literature searches, and expert panel review. Turnaround time averaged three weeks per case, and the diagnostic yield was approximately 30 percent, meaning that seven out of ten patients did not receive a molecular diagnosis through standard analysis.",
    ],
    solution: [
      "AIIMS Delhi adopted Deep Genome Research's Academic tier to augment their existing clinical genomics pipeline. The Variant Effect agent automated the initial annotation and prioritization of all variants in each exome, applying AlphaMissense and EVE pathogenicity predictions alongside ClinVar and gnomAD annotations.",
      "The critical innovation was the multi-omics integration capability. For cases where WES alone was insufficient, the team uploaded matching proteomic profiling data from mass spectrometry. The Research Orchestrator coordinated analysis across both data types, identifying cases where a variant predicted to be pathogenic at the DNA level correlated with reduced protein expression or altered post-translational modification patterns.",
      "The Literature Mining agent dramatically accelerated the case report search process. For each candidate variant, it queried PubMed, bioRxiv, and OMIM through MCP servers, returning relevant case reports with highlighted phenotype matches. The RAG chatbot allowed geneticists to query across all previously analyzed cases, identifying phenotype patterns across their patient cohort.",
      "The Structure Prediction agent provided structural context for variants of uncertain significance (VUS). By predicting the 3D structure of the affected protein and mapping the variant onto the structure, geneticists could assess whether the mutation disrupted a critical functional domain, active site, or protein-protein interaction interface.",
    ],
    results: [
      { metric: "Diagnostic yield", value: "Improved from 30% to 42% (40% relative improvement)" },
      { metric: "Case turnaround time", value: "Reduced from 3 weeks to 2 days" },
      { metric: "Variants analyzed per case", value: "50,000+ with automated prioritization" },
      { metric: "VUS reclassification rate", value: "18% of VUS upgraded to likely pathogenic with structural evidence" },
      { metric: "Cross-case pattern detection", value: "7 novel gene-disease associations identified in first 6 months" },
    ],
    quote: {
      text: "For our rare disease patients, every week of diagnostic delay means prolonged uncertainty for families. Deep Genome Research cut our turnaround from weeks to days without sacrificing rigor. The multi-omics integration and structural analysis of VUS variants have been game-changers for our diagnostic yield.",
      author: "Dr. Rajiv Kapoor",
      title: "Professor of Medical Genetics, AIIMS Delhi",
    },
  },

  "genomescan-labs-variant-annotation": {
    slug: "genomescan-labs-variant-annotation",
    company: "GenomeScan Labs",
    initial: "G",
    color: "bg-purple-500",
    industry: "Diagnostics",
    headline: "High-Throughput Variant Annotation Pipeline at GenomeScan Labs",
    challenge: [
      "GenomeScan Labs is a clinical diagnostics company offering genetic testing panels for hereditary cancer, cardiovascular disease, and pharmacogenomics. They process over 10,000 patient samples per month across their CAP-accredited laboratory network. Each sample generates a VCF file containing hundreds to thousands of variants that require annotation, classification, and clinical interpretation.",
      "Their existing variant annotation pipeline was a patchwork of open-source tools (ANNOVAR, VEP, InterVar) connected by custom shell scripts. The pipeline was fragile, difficult to maintain, and required significant manual intervention when tools updated their databases or changed output formats. Variant classification followed ACMG guidelines but required substantial analyst time for each case.",
      "Scaling the pipeline to handle increasing sample volumes was becoming untenable. Each new testing panel required weeks of pipeline engineering to add the appropriate annotation sources and classification rules. The company needed a solution that could handle high-throughput variant annotation with consistent, auditable, and reproducible results.",
    ],
    solution: [
      "GenomeScan Labs integrated Deep Genome Research's API into their production pipeline. Each VCF file is submitted to the Variant Effect agent through the platform's batch processing endpoint. The agent applies a comprehensive annotation stack including ClinVar, gnomAD population frequencies, AlphaMissense pathogenicity predictions, EVE evolutionary constraint scores, and ACMG classification criteria.",
      "The MCP architecture proved critical for this use case. Rather than maintaining custom integrations with each annotation database, GenomeScan relies on Deep Genome Research's database access MCP servers, which handle version management, API rate limiting, and response normalization. When ClinVar releases a monthly update, the platform's MCP server automatically reflects the new data without any pipeline changes on GenomeScan's end.",
      "For variants of uncertain significance, the Structure Prediction agent provides automated structural assessment. The agent predicts the 3D structure of the affected protein, maps the variant onto the structure, and evaluates whether it disrupts critical structural features. This additional evidence layer helps analysts make more confident classifications.",
      "All annotation results are stored in GenomeScan's tenant-isolated data vault. The RAG chatbot allows their genetic counselors to query across all previously annotated variants, identifying patterns and precedents that inform clinical interpretation. Audit logging ensures full traceability for regulatory compliance.",
    ],
    results: [
      { metric: "Processing throughput", value: "10x increase (10,000+ VCF files per month)" },
      { metric: "Per-file processing time", value: "Under 90 seconds for a standard panel VCF" },
      { metric: "ClinVar concordance", value: "98.7% agreement on pathogenic/benign classifications" },
      { metric: "Pipeline maintenance effort", value: "Reduced from 2 FTEs to 0.3 FTE" },
      { metric: "New panel onboarding time", value: "Reduced from 3 weeks to 2 days" },
    ],
    quote: {
      text: "We were drowning in pipeline maintenance and struggling to keep our annotation databases current. Deep Genome Research replaced our entire custom pipeline with a managed service that is faster, more accurate, and requires a fraction of the engineering effort. The MCP architecture means we never worry about database updates again.",
      author: "Dr. Priya Sharma",
      title: "Director of Bioinformatics, GenomeScan Labs",
    },
  },
};

export function generateStaticParams() {
  return Object.keys(CASE_STUDIES).map((slug) => ({ slug }));
}

export default async function CaseStudyPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const cs = CASE_STUDIES[slug];

  if (!cs) {
    notFound();
  }

  return (
    <div className="mx-auto max-w-3xl px-6 py-12 lg:px-12">
      {/* Back link */}
      <a
        href="/case-studies"
        className="mb-8 inline-flex items-center gap-2 text-sm text-[var(--dgr-text-secondary)] transition-colors hover:text-accent-500"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Case Studies
      </a>

      {/* Header */}
      <div className="mb-8 flex items-start gap-5">
        <div
          className={`flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl ${cs.color} text-2xl font-bold text-white`}
        >
          {cs.initial}
        </div>
        <div>
          <span className="inline-block rounded-full border border-[var(--dgr-border)] px-3 py-1 text-xs font-medium text-[var(--dgr-text-secondary)]">
            {cs.industry}
          </span>
          <h1 className="mt-2 text-3xl font-extrabold leading-tight tracking-tight text-[var(--dgr-text)]">
            {cs.headline}
          </h1>
          <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
            {cs.company}
          </p>
        </div>
      </div>

      {/* Challenge */}
      <section className="mb-10">
        <h2 className="mb-4 text-xl font-bold text-[var(--dgr-text)]">
          The Challenge
        </h2>
        {cs.challenge.map((p, i) => (
          <p
            key={i}
            className="mb-4 text-base leading-relaxed text-[var(--dgr-text-secondary)]"
          >
            {p}
          </p>
        ))}
      </section>

      {/* Solution */}
      <section className="mb-10">
        <h2 className="mb-4 text-xl font-bold text-[var(--dgr-text)]">
          The Solution
        </h2>
        {cs.solution.map((p, i) => (
          <p
            key={i}
            className="mb-4 text-base leading-relaxed text-[var(--dgr-text-secondary)]"
          >
            {p}
          </p>
        ))}
      </section>

      {/* Results */}
      <section className="mb-10">
        <h2 className="mb-6 text-xl font-bold text-[var(--dgr-text)]">
          Results
        </h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {cs.results.map((r, i) => (
            <div
              key={i}
              className="rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-5"
            >
              <p className="text-xl font-bold text-accent-600 dark:text-accent-400">
                {r.value}
              </p>
              <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
                {r.metric}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Quote */}
      <section className="mb-12 rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-8">
        <Quote className="mb-4 h-8 w-8 text-accent-300" />
        <blockquote className="text-lg leading-relaxed text-[var(--dgr-text)]">
          &ldquo;{cs.quote.text}&rdquo;
        </blockquote>
        <div className="mt-6 border-t border-[var(--dgr-border)] pt-4">
          <p className="font-semibold text-[var(--dgr-text)]">
            {cs.quote.author}
          </p>
          <p className="text-sm text-[var(--dgr-text-secondary)]">
            {cs.quote.title}
          </p>
        </div>
      </section>

      {/* CTA */}
      <div className="rounded-2xl bg-gradient-to-r from-primary-700 to-accent-600 p-8 text-center text-white">
        <h3 className="text-2xl font-bold">
          See how Deep Genome Research can help your team
        </h3>
        <p className="mt-2 text-primary-100">
          Schedule a personalized demo to explore the platform with your own
          data and research questions.
        </p>
        <a
          href="/contact"
          className="mt-6 inline-flex items-center gap-2 rounded-xl bg-white px-8 py-3 text-sm font-semibold text-primary-700 shadow-lg transition-all hover:shadow-xl"
        >
          Request a Demo
          <ArrowRight className="h-4 w-4" />
        </a>
      </div>
    </div>
  );
}
