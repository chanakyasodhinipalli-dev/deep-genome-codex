import { ArrowRight, TrendingUp, Clock, Zap } from "lucide-react";

const CASE_STUDIES = [
  {
    slug: "dharma-therapeutics-kinase-inhibitor",
    company: "Dharma Therapeutics",
    initial: "D",
    color: "bg-blue-500",
    industry: "Drug Discovery",
    headline: "Accelerating Kinase Inhibitor Discovery at Dharma Therapeutics",
    summary:
      "Dharma Therapeutics reduced their protein structure analysis and target validation cycle from weeks to hours by leveraging Deep Genome Research's structure prediction and pathway analysis agents.",
    metrics: [
      { icon: Clock, label: "Analysis Time", value: "85% faster" },
      { icon: TrendingUp, label: "Candidates Identified", value: "3x more" },
      { icon: Zap, label: "Time to IND", value: "4 months saved" },
    ],
  },
  {
    slug: "aiims-delhi-rare-disease",
    company: "AIIMS Delhi",
    initial: "A",
    color: "bg-emerald-500",
    industry: "Academic / Clinical",
    headline:
      "Multi-Omics Integration for Rare Disease Research at AIIMS Delhi",
    summary:
      "The rare disease genomics team at AIIMS Delhi integrated whole-exome sequencing with proteomic profiling data to identify causal variants in previously undiagnosed patients, reducing diagnostic odyssey timelines.",
    metrics: [
      { icon: TrendingUp, label: "Diagnostic Yield", value: "42% improvement" },
      { icon: Clock, label: "Turnaround", value: "2 days vs 3 weeks" },
      { icon: Zap, label: "Variants Analyzed", value: "50,000+ per case" },
    ],
  },
  {
    slug: "genomescan-labs-variant-annotation",
    company: "GenomeScan Labs",
    initial: "G",
    color: "bg-purple-500",
    industry: "Diagnostics",
    headline:
      "High-Throughput Variant Annotation Pipeline at GenomeScan Labs",
    summary:
      "GenomeScan Labs automated their variant annotation workflow using Deep Genome Research's Variant Effect agent, processing over 10,000 VCF files per month with consistent, reproducible pathogenicity predictions.",
    metrics: [
      { icon: Zap, label: "Throughput", value: "10x increase" },
      { icon: TrendingUp, label: "Concordance", value: "98.7% with ClinVar" },
      { icon: Clock, label: "Per-File Processing", value: "< 90 seconds" },
    ],
  },
];

export default function CaseStudiesPage() {
  return (
    <div className="mx-auto max-w-6xl px-6 py-12 lg:px-12">
      <div className="mb-12">
        <h1 className="text-4xl font-extrabold tracking-tight text-[var(--dgr-text)]">
          Case Studies
        </h1>
        <p className="mt-3 text-lg text-[var(--dgr-text-secondary)]">
          See how research teams and biotech companies use Deep Genome Research
          to accelerate discovery and streamline their bioinformatics workflows.
        </p>
      </div>

      <div className="space-y-8">
        {CASE_STUDIES.map((cs) => (
          <a
            key={cs.slug}
            href={`/case-studies/${cs.slug}`}
            className="group block overflow-hidden rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] transition-all hover:border-accent-300 hover:shadow-lg"
          >
            <div className="flex flex-col lg:flex-row">
              {/* Left: company info */}
              <div className="flex flex-col justify-center border-b border-[var(--dgr-border)] p-8 lg:w-72 lg:border-b-0 lg:border-r">
                <div
                  className={`flex h-16 w-16 items-center justify-center rounded-2xl ${cs.color} text-2xl font-bold text-white`}
                >
                  {cs.initial}
                </div>
                <h3 className="mt-4 text-lg font-bold text-[var(--dgr-text)]">
                  {cs.company}
                </h3>
                <span className="mt-1 inline-block rounded-full border border-[var(--dgr-border)] px-3 py-1 text-xs font-medium text-[var(--dgr-text-secondary)]">
                  {cs.industry}
                </span>
              </div>

              {/* Right: content */}
              <div className="flex flex-1 flex-col justify-between p-8">
                <div>
                  <h2 className="text-xl font-bold text-[var(--dgr-text)] group-hover:text-accent-600 dark:group-hover:text-accent-400">
                    {cs.headline}
                  </h2>
                  <p className="mt-3 text-sm leading-relaxed text-[var(--dgr-text-secondary)]">
                    {cs.summary}
                  </p>
                </div>

                <div className="mt-6 flex flex-wrap items-center gap-6">
                  {cs.metrics.map((m, idx) => {
                    const Icon = m.icon;
                    return (
                      <div key={idx} className="flex items-center gap-2">
                        <Icon className="h-4 w-4 text-accent-500" />
                        <div>
                          <p className="text-lg font-bold text-[var(--dgr-text)]">
                            {m.value}
                          </p>
                          <p className="text-xs text-[var(--dgr-text-secondary)]">
                            {m.label}
                          </p>
                        </div>
                      </div>
                    );
                  })}

                  <div className="ml-auto flex items-center gap-1 text-sm font-medium text-accent-600 dark:text-accent-400">
                    Read Case Study
                    <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
                  </div>
                </div>
              </div>
            </div>
          </a>
        ))}
      </div>
    </div>
  );
}
