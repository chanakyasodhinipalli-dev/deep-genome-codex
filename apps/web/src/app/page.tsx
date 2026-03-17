"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  Dna,
  ArrowRight,
  Shield,
  Cpu,
  Database,
  MessageSquare,
  Box,
  GitBranch,
  FileText,
  Upload,
  Sparkles,
  Lightbulb,
  Lock,
  CheckCircle2,
  Menu,
  X,
} from "lucide-react";
import { useUser } from "@/lib/api/auth";
import { LoadingScreen } from "@/components/shared/LoadingScreen";

const NAV_LINKS = [
  { label: "Features", href: "#features" },
  { label: "Pricing", href: "/pricing" },
  { label: "Blog", href: "/blog" },
  { label: "Docs", href: "/docs" },
  { label: "Case Studies", href: "/case-studies" },
  { label: "Contact", href: "/contact" },
];

const INSTITUTIONS = [
  "IISc Bangalore",
  "AIIMS Delhi",
  "Tata Memorial",
  "NCBS",
  "InStem",
];

const STATS = [
  { value: "7", label: "Specialized AI Agents" },
  { value: "15+", label: "MCP Tool Integrations" },
  { value: "SOC 2", label: "Type II Certified" },
  { value: "HIPAA", label: "Compliant" },
];

const FEATURES = [
  {
    icon: Cpu,
    title: "Agentic AI Orchestration",
    description:
      "LangGraph-powered agents plan, execute, and iterate on complex research workflows autonomously with full reasoning transparency.",
    color: "blue",
  },
  {
    icon: Database,
    title: "MCP Tool Integration",
    description:
      "BLAST, KEGG, Reactome, PDB, ClinVar \u2014 all accessible via standardized MCP servers with zero custom integrations needed.",
    color: "accent",
  },
  {
    icon: MessageSquare,
    title: "RAG Over Your Data",
    description:
      "Query proprietary datasets via natural language with hybrid BM25+vector retrieval, citations, and confidence scores.",
    color: "purple",
  },
  {
    icon: Box,
    title: "Structure Prediction",
    description:
      "Chai-1, Boltz-2, and ESMFold with interactive Mol* 3D viewer, quality assessment, and side-by-side comparison.",
    color: "emerald",
  },
  {
    icon: GitBranch,
    title: "Variant Effect Analysis",
    description:
      "AlphaMissense, EVE, and ClinVar annotation with pathogenicity scoring, population frequency data, and clinical interpretation.",
    color: "amber",
  },
  {
    icon: FileText,
    title: "Publication-Ready Reports",
    description:
      "AI-synthesized reports with figures, tables, citations, and methodology sections exported to PDF or DOCX.",
    color: "rose",
  },
];

const STEPS = [
  {
    icon: Upload,
    step: "01",
    title: "Upload",
    description:
      "Upload your FASTA, VCF, or other genomic data securely. Data is encrypted at rest and in transit within your tenant boundary.",
  },
  {
    icon: Sparkles,
    step: "02",
    title: "Analyze",
    description:
      "AI agents orchestrate the right tools for your research question \u2014 selecting optimal pipelines, parameters, and validation strategies.",
  },
  {
    icon: Lightbulb,
    step: "03",
    title: "Discover",
    description:
      "Get AI-interpreted results with citations, confidence scores, reasoning traces, and suggested next steps for your research.",
  },
];

const PRICING_TIERS = [
  {
    name: "Academic",
    price: "Free",
    period: "",
    description: "For universities and students",
    credits: "500 credits/mo",
    seats: "5 seats",
    cta: "Get Started Free",
    ctaHref: "/api/auth/login",
    highlighted: false,
    accent: false,
  },
  {
    name: "Starter",
    price: "$3,500",
    period: "/mo",
    description: "For small biotech teams",
    credits: "5,000 credits/mo",
    seats: "20 seats",
    cta: "Start Free Trial",
    ctaHref: "/api/auth/login",
    highlighted: false,
    accent: false,
  },
  {
    name: "Professional",
    price: "$15,000",
    period: "/mo",
    description: "For mid-size organizations",
    credits: "25,000 credits/mo",
    seats: "200 seats",
    cta: "Contact Sales",
    ctaHref: "/contact",
    highlighted: true,
    accent: false,
  },
  {
    name: "Enterprise",
    price: "Custom",
    period: "",
    description: "For pharmaceutical companies",
    credits: "Unlimited credits",
    seats: "Unlimited seats",
    cta: "Schedule Demo",
    ctaHref: "/contact",
    highlighted: false,
    accent: true,
  },
];

const FOOTER_LINKS = {
  Company: [
    { label: "About", href: "/about" },
    { label: "Careers", href: "/careers" },
    { label: "Blog", href: "/blog" },
    { label: "Contact", href: "/contact" },
  ],
  Product: [
    { label: "Features", href: "#features" },
    { label: "Pricing", href: "/pricing" },
    { label: "Documentation", href: "/docs" },
    { label: "API Reference", href: "/docs/api" },
  ],
  Resources: [
    { label: "Case Studies", href: "/case-studies" },
    { label: "Partners", href: "/partners" },
    { label: "Status Page", href: "/status" },
    { label: "Changelog", href: "/changelog" },
  ],
  Legal: [
    { label: "Privacy Policy", href: "/privacy" },
    { label: "Terms of Service", href: "/terms" },
    { label: "Data Processing Agreement", href: "/dpa" },
  ],
};

const COLOR_MAP: Record<string, { bg: string; text: string }> = {
  blue: {
    bg: "bg-blue-100 dark:bg-blue-900/30",
    text: "text-blue-600 dark:text-blue-400",
  },
  accent: {
    bg: "bg-accent-100 dark:bg-accent-900/30",
    text: "text-accent-600 dark:text-accent-400",
  },
  purple: {
    bg: "bg-purple-100 dark:bg-purple-900/30",
    text: "text-purple-600 dark:text-purple-400",
  },
  emerald: {
    bg: "bg-emerald-100 dark:bg-emerald-900/30",
    text: "text-emerald-600 dark:text-emerald-400",
  },
  amber: {
    bg: "bg-amber-100 dark:bg-amber-900/30",
    text: "text-amber-600 dark:text-amber-400",
  },
  rose: {
    bg: "bg-rose-100 dark:bg-rose-900/30",
    text: "text-rose-600 dark:text-rose-400",
  },
};

export default function LandingPage() {
  const router = useRouter();
  const { data: user, isLoading } = useUser();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  useEffect(() => {
    if (user) {
      router.replace("/dashboard");
    }
  }, [user, router]);

  if (isLoading) {
    return <LoadingScreen message="Loading Deep Genome Research..." />;
  }

  if (user) {
    return <LoadingScreen message="Redirecting to dashboard..." />;
  }

  return (
    <div className="flex min-h-screen flex-col bg-[var(--dgr-bg)]">
      {/* Header */}
      <header className="sticky top-0 z-50 border-b border-[var(--dgr-border)] bg-[var(--dgr-bg)]/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-accent-500 text-sm font-bold text-white">
              DG
            </div>
            <span className="text-lg font-bold text-[var(--dgr-text)]">
              Deep Genome Research
            </span>
          </div>

          {/* Desktop Nav */}
          <nav className="hidden items-center gap-1 lg:flex">
            {NAV_LINKS.map((link) => (
              <Link
                key={link.label}
                href={link.href}
                className="rounded-lg px-3 py-2 text-sm font-medium text-[var(--dgr-text-secondary)] transition-colors hover:bg-[var(--dgr-bg-secondary)] hover:text-[var(--dgr-text)]"
              >
                {link.label}
              </Link>
            ))}
          </nav>

          <div className="hidden items-center gap-3 lg:flex">
            <a
              href="/api/auth/login"
              className="rounded-lg px-4 py-2 text-sm font-medium text-[var(--dgr-text-secondary)] transition-colors hover:text-[var(--dgr-text)]"
            >
              Sign In
            </a>
            <a
              href="/api/auth/login"
              className="rounded-lg bg-accent-500 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-accent-600"
            >
              Get Started Free
            </a>
          </div>

          {/* Mobile menu button */}
          <button
            type="button"
            className="rounded-lg p-2 text-[var(--dgr-text-secondary)] lg:hidden"
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            aria-label="Toggle menu"
          >
            {mobileMenuOpen ? (
              <X className="h-6 w-6" />
            ) : (
              <Menu className="h-6 w-6" />
            )}
          </button>
        </div>

        {/* Mobile Nav */}
        {mobileMenuOpen && (
          <div className="border-t border-[var(--dgr-border)] px-4 pb-4 pt-2 lg:hidden">
            {NAV_LINKS.map((link) => (
              <Link
                key={link.label}
                href={link.href}
                className="block rounded-lg px-3 py-2.5 text-sm font-medium text-[var(--dgr-text-secondary)] transition-colors hover:bg-[var(--dgr-bg-secondary)] hover:text-[var(--dgr-text)]"
                onClick={() => setMobileMenuOpen(false)}
              >
                {link.label}
              </Link>
            ))}
            <div className="mt-3 flex flex-col gap-2 border-t border-[var(--dgr-border)] pt-3">
              <a
                href="/api/auth/login"
                className="rounded-lg px-3 py-2.5 text-sm font-medium text-[var(--dgr-text-secondary)]"
              >
                Sign In
              </a>
              <a
                href="/api/auth/login"
                className="rounded-lg bg-accent-500 px-3 py-2.5 text-center text-sm font-semibold text-white"
              >
                Get Started Free
              </a>
            </div>
          </div>
        )}
      </header>

      <main>
        {/* Hero Section */}
        <section className="px-4 pb-16 pt-16 sm:px-6 sm:pt-24 lg:px-8 lg:pt-32">
          <div className="mx-auto max-w-4xl animate-fade-in text-center">
            <div className="mx-auto mb-6 flex h-14 w-14 items-center justify-center rounded-2xl bg-accent-100 dark:bg-accent-900/30">
              <Dna className="h-7 w-7 text-accent-600 dark:text-accent-400" />
            </div>
            <h1 className="text-4xl font-extrabold tracking-tight text-[var(--dgr-text)] sm:text-5xl lg:text-6xl">
              The AI Research Scientist
              <br />
              <span className="bg-gradient-to-r from-primary-600 to-accent-500 bg-clip-text text-transparent">
                for Your Genomic Data
              </span>
            </h1>
            <p className="mx-auto mt-6 max-w-2xl text-lg leading-relaxed text-[var(--dgr-text-secondary)] sm:text-xl">
              Modernize your bioinformatics research with agentic AI
              orchestration, MCP-powered tool integration, and RAG-enhanced
              analysis across your proprietary datasets.
            </p>
            <div className="mt-10 flex flex-col items-center gap-4 sm:flex-row sm:justify-center">
              <a
                href="/api/auth/login"
                className="inline-flex items-center gap-2 rounded-xl bg-accent-500 px-8 py-3.5 text-base font-semibold text-white shadow-lg transition-all hover:bg-accent-600 hover:shadow-xl"
              >
                Start Free Academic Tier
                <ArrowRight className="h-5 w-5" />
              </a>
              <a
                href="/contact"
                className="inline-flex items-center gap-2 rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-8 py-3.5 text-base font-semibold text-[var(--dgr-text)] transition-all hover:border-primary-400 hover:shadow-md"
              >
                Schedule Demo
              </a>
            </div>

            {/* Trust badges */}
            <div className="mt-16">
              <p className="text-sm font-medium text-[var(--dgr-text-secondary)]">
                Trusted by researchers at leading institutions
              </p>
              <div className="mt-4 flex flex-wrap items-center justify-center gap-x-8 gap-y-3">
                {INSTITUTIONS.map((name) => (
                  <span
                    key={name}
                    className="text-sm font-semibold tracking-wide text-[var(--dgr-text-secondary)]/60"
                  >
                    {name}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Social Proof Bar */}
        <section className="border-y border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]">
          <div className="mx-auto grid max-w-5xl grid-cols-2 gap-6 px-4 py-8 sm:px-6 md:grid-cols-4 lg:px-8">
            {STATS.map((stat) => (
              <div
                key={stat.label}
                className="animate-slide-up text-center"
              >
                <p className="text-2xl font-extrabold text-[var(--dgr-text)] sm:text-3xl">
                  {stat.value}
                </p>
                <p className="mt-1 text-sm font-medium text-[var(--dgr-text-secondary)]">
                  {stat.label}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* Features Grid */}
        <section id="features" className="px-4 py-20 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-6xl">
            <div className="text-center">
              <h2 className="text-3xl font-extrabold tracking-tight text-[var(--dgr-text)] sm:text-4xl">
                Everything you need for genomic research
              </h2>
              <p className="mx-auto mt-4 max-w-2xl text-lg text-[var(--dgr-text-secondary)]">
                Seven specialized AI agents, 15+ MCP tool integrations, and
                enterprise-grade security \u2014 all in one platform.
              </p>
            </div>
            <div className="mt-16 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
              {FEATURES.map((feature, i) => {
                const colors = COLOR_MAP[feature.color];
                const Icon = feature.icon;
                return (
                  <div
                    key={feature.title}
                    className="animate-slide-up rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-7 transition-shadow hover:shadow-lg"
                    style={{ animationDelay: `${i * 80}ms` }}
                  >
                    <div
                      className={`flex h-12 w-12 items-center justify-center rounded-xl ${colors.bg}`}
                    >
                      <Icon className={`h-6 w-6 ${colors.text}`} />
                    </div>
                    <h3 className="mt-5 text-lg font-bold text-[var(--dgr-text)]">
                      {feature.title}
                    </h3>
                    <p className="mt-2 text-sm leading-relaxed text-[var(--dgr-text-secondary)]">
                      {feature.description}
                    </p>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* How It Works */}
        <section className="border-y border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-4 py-20 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-5xl">
            <div className="text-center">
              <h2 className="text-3xl font-extrabold tracking-tight text-[var(--dgr-text)] sm:text-4xl">
                How it works
              </h2>
              <p className="mx-auto mt-4 max-w-xl text-lg text-[var(--dgr-text-secondary)]">
                From data upload to discovery in three steps.
              </p>
            </div>
            <div className="mt-16 grid gap-8 md:grid-cols-3">
              {STEPS.map((step, i) => {
                const Icon = step.icon;
                return (
                  <div
                    key={step.title}
                    className="animate-slide-up relative text-center"
                    style={{ animationDelay: `${i * 120}ms` }}
                  >
                    <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-primary-700 text-white shadow-lg">
                      <Icon className="h-7 w-7" />
                    </div>
                    <span className="mt-4 inline-block text-xs font-bold uppercase tracking-widest text-accent-500">
                      Step {step.step}
                    </span>
                    <h3 className="mt-2 text-xl font-bold text-[var(--dgr-text)]">
                      {step.title}
                    </h3>
                    <p className="mt-3 text-sm leading-relaxed text-[var(--dgr-text-secondary)]">
                      {step.description}
                    </p>
                    {i < STEPS.length - 1 && (
                      <div className="absolute right-0 top-8 hidden translate-x-1/2 md:block">
                        <ArrowRight className="h-5 w-5 text-[var(--dgr-text-secondary)]/40" />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* Pricing Preview */}
        <section className="px-4 py-20 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-6xl">
            <div className="text-center">
              <h2 className="text-3xl font-extrabold tracking-tight text-[var(--dgr-text)] sm:text-4xl">
                Pricing for every stage of research
              </h2>
              <p className="mx-auto mt-4 max-w-xl text-lg text-[var(--dgr-text-secondary)]">
                Start free with our Academic tier. Scale as your research grows.
              </p>
            </div>
            <div className="mt-14 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
              {PRICING_TIERS.map((tier) => (
                <div
                  key={tier.name}
                  className={`animate-slide-up relative rounded-2xl border p-6 transition-shadow hover:shadow-lg ${
                    tier.highlighted
                      ? "border-accent-500 bg-[var(--dgr-bg-secondary)] shadow-md ring-1 ring-accent-500"
                      : "border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]"
                  }`}
                >
                  {tier.highlighted && (
                    <span className="absolute -top-3 left-1/2 -translate-x-1/2 rounded-full bg-accent-500 px-3 py-0.5 text-xs font-bold text-white">
                      Most Popular
                    </span>
                  )}
                  <h3 className="text-lg font-bold text-[var(--dgr-text)]">
                    {tier.name}
                  </h3>
                  <p className="mt-1 text-sm text-[var(--dgr-text-secondary)]">
                    {tier.description}
                  </p>
                  <div className="mt-4">
                    <span className="text-3xl font-extrabold text-[var(--dgr-text)]">
                      {tier.price}
                    </span>
                    {tier.period && (
                      <span className="text-sm text-[var(--dgr-text-secondary)]">
                        {tier.period}
                      </span>
                    )}
                  </div>
                  <div className="mt-4 space-y-2 text-sm text-[var(--dgr-text-secondary)]">
                    <p>{tier.credits}</p>
                    <p>{tier.seats}</p>
                  </div>
                  <a
                    href={tier.ctaHref}
                    className={`mt-6 block w-full rounded-lg py-2.5 text-center text-sm font-semibold transition-colors ${
                      tier.highlighted
                        ? "bg-accent-500 text-white hover:bg-accent-600"
                        : "border border-[var(--dgr-border)] bg-[var(--dgr-bg)] text-[var(--dgr-text)] hover:bg-surface-100 dark:hover:bg-surface-800"
                    }`}
                  >
                    {tier.cta}
                  </a>
                </div>
              ))}
            </div>
            <div className="mt-8 text-center">
              <Link
                href="/pricing"
                className="inline-flex items-center gap-1.5 text-sm font-semibold text-accent-600 transition-colors hover:text-accent-500 dark:text-accent-400"
              >
                View full pricing comparison
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </section>

        {/* Compliance & Security */}
        <section className="border-y border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-4 py-20 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-5xl">
            <div className="text-center">
              <h2 className="text-3xl font-extrabold tracking-tight text-[var(--dgr-text)] sm:text-4xl">
                Enterprise-grade security
              </h2>
              <p className="mx-auto mt-4 max-w-2xl text-lg text-[var(--dgr-text-secondary)]">
                Your proprietary data never leaves your tenant boundary. We
                enforce strict isolation at every layer.
              </p>
            </div>
            <div className="mt-14 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
              <div className="animate-slide-up rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] p-6 text-center">
                <Shield className="mx-auto h-8 w-8 text-primary-500" />
                <h4 className="mt-3 text-sm font-bold text-[var(--dgr-text)]">
                  SOC 2 Type II
                </h4>
                <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                  Independently audited security controls
                </p>
              </div>
              <div className="animate-slide-up rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] p-6 text-center">
                <CheckCircle2 className="mx-auto h-8 w-8 text-accent-500" />
                <h4 className="mt-3 text-sm font-bold text-[var(--dgr-text)]">
                  HIPAA Compliant
                </h4>
                <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                  BAA available for healthcare data
                </p>
              </div>
              <div className="animate-slide-up rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] p-6 text-center">
                <Lock className="mx-auto h-8 w-8 text-emerald-500" />
                <h4 className="mt-3 text-sm font-bold text-[var(--dgr-text)]">
                  AES-256 Encryption
                </h4>
                <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                  Data encrypted at rest and in transit
                </p>
              </div>
              <div className="animate-slide-up rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] p-6 text-center">
                <Database className="mx-auto h-8 w-8 text-amber-500" />
                <h4 className="mt-3 text-sm font-bold text-[var(--dgr-text)]">
                  Tenant Isolation
                </h4>
                <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                  Row-level security with full audit logging
                </p>
              </div>
            </div>
            <p className="mx-auto mt-8 max-w-2xl text-center text-sm leading-relaxed text-[var(--dgr-text-secondary)]">
              Every query is logged and auditable. Data residency options
              available for EU, US, and APAC regions. Custom VPC deployments for
              enterprise customers ensure your genomic data remains within your
              infrastructure.
            </p>
          </div>
        </section>

        {/* CTA Section */}
        <section className="px-4 py-20 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-3xl animate-fade-in text-center">
            <h2 className="text-3xl font-extrabold tracking-tight text-[var(--dgr-text)] sm:text-4xl">
              Ready to accelerate your research?
            </h2>
            <p className="mx-auto mt-4 max-w-xl text-lg text-[var(--dgr-text-secondary)]">
              Join hundreds of researchers using Deep Genome Research to make
              breakthroughs faster.
            </p>
            <div className="mt-10 flex flex-col items-center gap-4 sm:flex-row sm:justify-center">
              <a
                href="/api/auth/login"
                className="inline-flex items-center gap-2 rounded-xl bg-accent-500 px-8 py-3.5 text-base font-semibold text-white shadow-lg transition-all hover:bg-accent-600 hover:shadow-xl"
              >
                Start Free Academic Tier
                <ArrowRight className="h-5 w-5" />
              </a>
              <a
                href="/contact"
                className="inline-flex items-center gap-2 rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-8 py-3.5 text-base font-semibold text-[var(--dgr-text)] transition-all hover:border-primary-400 hover:shadow-md"
              >
                Schedule a Demo
              </a>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)]">
        <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
          <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-5">
            {/* Brand */}
            <div className="lg:col-span-1">
              <div className="flex items-center gap-2">
                <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent-500 text-xs font-bold text-white">
                  DG
                </div>
                <span className="text-sm font-bold text-[var(--dgr-text)]">
                  Deep Genome Research
                </span>
              </div>
              <p className="mt-3 text-xs leading-relaxed text-[var(--dgr-text-secondary)]">
                AI-native bioinformatics platform for the next generation of
                genomic research.
              </p>
            </div>

            {/* Link columns */}
            {Object.entries(FOOTER_LINKS).map(([category, links]) => (
              <div key={category}>
                <h4 className="text-xs font-bold uppercase tracking-wider text-[var(--dgr-text)]">
                  {category}
                </h4>
                <ul className="mt-3 space-y-2">
                  {links.map((link) => (
                    <li key={link.label}>
                      <Link
                        href={link.href}
                        className="text-sm text-[var(--dgr-text-secondary)] transition-colors hover:text-[var(--dgr-text)]"
                      >
                        {link.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>

          <div className="mt-10 border-t border-[var(--dgr-border)] pt-6">
            <p className="text-center text-xs text-[var(--dgr-text-secondary)]">
              &copy; 2024&ndash;2026 AI.MeD Technologies. All rights reserved.
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}
