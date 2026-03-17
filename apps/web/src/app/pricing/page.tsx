"use client";

import { useState } from "react";
import Link from "next/link";
import {
  Dna,
  ArrowRight,
  Check,
  X as XIcon,
  Menu,
  X,
  ChevronDown,
} from "lucide-react";

const NAV_LINKS = [
  { label: "Features", href: "/#features" },
  { label: "Pricing", href: "/pricing" },
  { label: "Blog", href: "/blog" },
  { label: "Docs", href: "/docs" },
  { label: "Case Studies", href: "/case-studies" },
  { label: "Contact", href: "/contact" },
];

const FOOTER_LINKS = {
  Company: [
    { label: "About", href: "/about" },
    { label: "Careers", href: "/careers" },
    { label: "Blog", href: "/blog" },
    { label: "Contact", href: "/contact" },
  ],
  Product: [
    { label: "Features", href: "/#features" },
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

interface Tier {
  name: string;
  monthlyPrice: string;
  annualPrice: string;
  annualTotal: string;
  description: string;
  credits: string;
  seats: string;
  projects: string;
  highlights: string[];
  cta: string;
  ctaHref: string;
  highlighted: boolean;
}

const TIERS: Tier[] = [
  {
    name: "Academic",
    monthlyPrice: "$0",
    annualPrice: "$0",
    annualTotal: "$0/yr",
    description: "For universities and students",
    credits: "500 AI credits/mo",
    seats: "5 seats",
    projects: "1 project",
    highlights: [
      "Basic BLAST search",
      "Sequence analysis",
      "RAG chatbot (5 queries/day)",
      "Community support",
    ],
    cta: "Get Started Free",
    ctaHref: "/api/auth/login",
    highlighted: false,
  },
  {
    name: "Starter",
    monthlyPrice: "$3,500",
    annualPrice: "$3,150",
    annualTotal: "$37,800/yr",
    description: "For small biotech teams",
    credits: "5,000 AI credits/mo",
    seats: "20 seats",
    projects: "10 projects",
    highlights: [
      "Structure prediction",
      "Pathway analysis",
      "Multi-modal RAG",
      "Email support",
      "API access",
      "Webhooks",
    ],
    cta: "Start Free Trial",
    ctaHref: "/api/auth/login",
    highlighted: false,
  },
  {
    name: "Professional",
    monthlyPrice: "$15,000",
    annualPrice: "$13,500",
    annualTotal: "$162,000/yr",
    description: "For mid-size organizations",
    credits: "25,000 AI credits/mo",
    seats: "200 seats",
    projects: "Unlimited projects",
    highlights: [
      "Variant effect analysis",
      "Report generation",
      "Priority GPU access",
      "SSO / SAML",
      "Audit logs",
      "Priority support",
    ],
    cta: "Contact Sales",
    ctaHref: "/contact",
    highlighted: true,
  },
  {
    name: "Enterprise",
    monthlyPrice: "Custom",
    annualPrice: "Custom",
    annualTotal: "Custom",
    description: "For pharmaceutical companies",
    credits: "Unlimited credits",
    seats: "Unlimited seats",
    projects: "Unlimited projects",
    highlights: [
      "Custom AI model fine-tuning",
      "Dedicated GPU cluster",
      "HIPAA / SOC 2",
      "Customer VPC",
      "24/7 phone support",
      "Custom integrations",
      "SLA guarantee",
    ],
    cta: "Schedule Demo",
    ctaHref: "/contact",
    highlighted: false,
  },
];

interface ComparisonCategory {
  name: string;
  features: {
    name: string;
    academic: boolean | string;
    starter: boolean | string;
    professional: boolean | string;
    enterprise: boolean | string;
  }[];
}

const COMPARISON: ComparisonCategory[] = [
  {
    name: "AI Agents",
    features: [
      {
        name: "Research Orchestrator",
        academic: true,
        starter: true,
        professional: true,
        enterprise: true,
      },
      {
        name: "Sequence Analysis Agent",
        academic: true,
        starter: true,
        professional: true,
        enterprise: true,
      },
      {
        name: "Structure Prediction Agent",
        academic: false,
        starter: true,
        professional: true,
        enterprise: true,
      },
      {
        name: "Pathway Analysis Agent",
        academic: false,
        starter: true,
        professional: true,
        enterprise: true,
      },
      {
        name: "Literature Mining Agent",
        academic: "5 queries/day",
        starter: "Unlimited",
        professional: "Unlimited",
        enterprise: "Unlimited",
      },
      {
        name: "Variant Effect Agent",
        academic: false,
        starter: false,
        professional: true,
        enterprise: true,
      },
      {
        name: "Report Generation Agent",
        academic: false,
        starter: false,
        professional: true,
        enterprise: true,
      },
    ],
  },
  {
    name: "Data & Analysis",
    features: [
      {
        name: "BLAST search",
        academic: "Basic",
        starter: "Advanced",
        professional: "Advanced",
        enterprise: "Advanced",
      },
      {
        name: "Sequence alignment",
        academic: true,
        starter: true,
        professional: true,
        enterprise: true,
      },
      {
        name: "Structure prediction (Chai-1, Boltz-2)",
        academic: false,
        starter: true,
        professional: true,
        enterprise: true,
      },
      {
        name: "Mol* 3D viewer",
        academic: false,
        starter: true,
        professional: true,
        enterprise: true,
      },
      {
        name: "Pathway mapping (KEGG, Reactome)",
        academic: false,
        starter: true,
        professional: true,
        enterprise: true,
      },
      {
        name: "Variant annotation (ClinVar)",
        academic: false,
        starter: false,
        professional: true,
        enterprise: true,
      },
      {
        name: "AlphaMissense / EVE scoring",
        academic: false,
        starter: false,
        professional: true,
        enterprise: true,
      },
      {
        name: "RAG over proprietary datasets",
        academic: "5 queries/day",
        starter: "Unlimited",
        professional: "Unlimited",
        enterprise: "Unlimited",
      },
      {
        name: "Publication-ready reports (PDF/DOCX)",
        academic: false,
        starter: false,
        professional: true,
        enterprise: true,
      },
      {
        name: "Custom AI model fine-tuning",
        academic: false,
        starter: false,
        professional: false,
        enterprise: true,
      },
    ],
  },
  {
    name: "Infrastructure",
    features: [
      {
        name: "API access",
        academic: false,
        starter: true,
        professional: true,
        enterprise: true,
      },
      {
        name: "Webhooks",
        academic: false,
        starter: true,
        professional: true,
        enterprise: true,
      },
      {
        name: "Priority GPU access",
        academic: false,
        starter: false,
        professional: true,
        enterprise: true,
      },
      {
        name: "Dedicated GPU cluster",
        academic: false,
        starter: false,
        professional: false,
        enterprise: true,
      },
      {
        name: "Customer VPC deployment",
        academic: false,
        starter: false,
        professional: false,
        enterprise: true,
      },
      {
        name: "Custom integrations",
        academic: false,
        starter: false,
        professional: false,
        enterprise: true,
      },
    ],
  },
  {
    name: "Security & Compliance",
    features: [
      {
        name: "Row-level security (RLS)",
        academic: true,
        starter: true,
        professional: true,
        enterprise: true,
      },
      {
        name: "Data encryption (AES-256)",
        academic: true,
        starter: true,
        professional: true,
        enterprise: true,
      },
      {
        name: "SSO / SAML",
        academic: false,
        starter: false,
        professional: true,
        enterprise: true,
      },
      {
        name: "Audit logs",
        academic: false,
        starter: false,
        professional: true,
        enterprise: true,
      },
      {
        name: "HIPAA compliance",
        academic: false,
        starter: false,
        professional: false,
        enterprise: true,
      },
      {
        name: "SOC 2 Type II",
        academic: false,
        starter: false,
        professional: false,
        enterprise: true,
      },
      {
        name: "Data residency options",
        academic: false,
        starter: false,
        professional: false,
        enterprise: true,
      },
    ],
  },
  {
    name: "Support",
    features: [
      {
        name: "Community support",
        academic: true,
        starter: true,
        professional: true,
        enterprise: true,
      },
      {
        name: "Email support",
        academic: false,
        starter: true,
        professional: true,
        enterprise: true,
      },
      {
        name: "Priority support",
        academic: false,
        starter: false,
        professional: true,
        enterprise: true,
      },
      {
        name: "24/7 phone support",
        academic: false,
        starter: false,
        professional: false,
        enterprise: true,
      },
      {
        name: "Dedicated account manager",
        academic: false,
        starter: false,
        professional: false,
        enterprise: true,
      },
      {
        name: "SLA guarantee",
        academic: false,
        starter: false,
        professional: false,
        enterprise: true,
      },
    ],
  },
];

const CREDIT_PRICING = [
  { operation: "BLAST search", cost: "$0.50" },
  { operation: "Structure prediction", cost: "$5.00" },
  { operation: "RAG query", cost: "$0.10" },
  { operation: "Variant annotation", cost: "$1.00" },
  { operation: "Report generation", cost: "$2.00" },
  { operation: "GPU hour", cost: "$3.00" },
];

const FAQ_ITEMS = [
  {
    question: "What counts as an AI credit?",
    answer:
      "An AI credit is consumed each time you use an AI-powered feature on the platform. Different operations consume different amounts of credits based on computational resources required. For example, a simple RAG query costs 0.10 credits while a structure prediction costs 5.00 credits. You can monitor your credit usage in real-time from your dashboard.",
  },
  {
    question: "Can I upgrade or downgrade at any time?",
    answer:
      "Yes. You can upgrade your plan at any time and the change takes effect immediately, with prorated billing for the remainder of your billing cycle. Downgrades take effect at the start of your next billing cycle so you retain access to features through the end of your current period.",
  },
  {
    question: "Do you offer a free trial for paid plans?",
    answer:
      "Yes, both the Starter and Professional plans come with a 14-day free trial. No credit card is required to start. You get full access to all features in the chosen tier during the trial period.",
  },
  {
    question: "What payment methods do you accept?",
    answer:
      "We accept all major credit cards (Visa, Mastercard, American Express), ACH bank transfers, and wire transfers. Enterprise customers can also pay via purchase order with NET-30 terms. We process payments through Stripe for maximum security.",
  },
  {
    question: "Is there a discount for annual billing?",
    answer:
      "Yes, annual billing provides a 10% discount compared to monthly billing. For example, the Starter plan is $3,500/month billed monthly, or $3,150/month ($37,800/year) billed annually. Enterprise customers can negotiate custom multi-year agreements.",
  },
  {
    question: "Can I use the platform for clinical/diagnostic purposes?",
    answer:
      "Deep Genome Research is currently designed for research use only (RUO) and is not intended for clinical diagnostics. However, our Enterprise tier includes HIPAA compliance, SOC 2 Type II certification, and can be deployed in your own VPC for regulated environments. Contact our team to discuss clinical validation pathways.",
  },
  {
    question: "How does the Academic tier work?",
    answer:
      "The Academic tier is free for verified university faculty, students, and non-profit researchers. You need to verify your institutional email address during sign-up. The tier includes 500 AI credits per month, 5 seats, and access to basic sequence analysis tools. It is ideal for coursework, thesis research, and exploratory projects.",
  },
  {
    question: "What happens when I run out of credits?",
    answer:
      "When you exhaust your monthly credit allocation, you can either wait for the next billing cycle when credits reset, purchase additional credit packs on-demand, or upgrade to a higher tier. You will receive notifications at 80% and 100% usage thresholds. Active analyses in progress will be completed even if you hit your limit.",
  },
];

function CellValue({ value }: { value: boolean | string }) {
  if (typeof value === "string") {
    return (
      <span className="text-xs font-medium text-[var(--dgr-text)]">
        {value}
      </span>
    );
  }
  return value ? (
    <Check className="mx-auto h-4 w-4 text-accent-500" />
  ) : (
    <XIcon className="mx-auto h-4 w-4 text-[var(--dgr-text-secondary)]/30" />
  );
}

function FAQItem({
  question,
  answer,
}: {
  question: string;
  answer: string;
}) {
  const [open, setOpen] = useState(false);

  return (
    <div className="border-b border-[var(--dgr-border)]">
      <button
        type="button"
        className="flex w-full items-center justify-between py-5 text-left"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
      >
        <span className="pr-4 text-sm font-semibold text-[var(--dgr-text)] sm:text-base">
          {question}
        </span>
        <ChevronDown
          className={`h-5 w-5 flex-shrink-0 text-[var(--dgr-text-secondary)] transition-transform duration-200 ${
            open ? "rotate-180" : ""
          }`}
        />
      </button>
      {open && (
        <div className="animate-fade-in pb-5">
          <p className="text-sm leading-relaxed text-[var(--dgr-text-secondary)]">
            {answer}
          </p>
        </div>
      )}
    </div>
  );
}

export default function PricingPage() {
  const [annual, setAnnual] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  return (
    <div className="flex min-h-screen flex-col bg-[var(--dgr-bg)]">
      {/* Header */}
      <header className="sticky top-0 z-50 border-b border-[var(--dgr-border)] bg-[var(--dgr-bg)]/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6 lg:px-8">
          <Link href="/" className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-accent-500 text-sm font-bold text-white">
              DG
            </div>
            <span className="text-lg font-bold text-[var(--dgr-text)]">
              Deep Genome Research
            </span>
          </Link>

          <nav className="hidden items-center gap-1 lg:flex">
            {NAV_LINKS.map((link) => (
              <Link
                key={link.label}
                href={link.href}
                className={`rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  link.href === "/pricing"
                    ? "text-[var(--dgr-text)]"
                    : "text-[var(--dgr-text-secondary)] hover:bg-[var(--dgr-bg-secondary)] hover:text-[var(--dgr-text)]"
                }`}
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
        {/* Pricing Headline */}
        <section className="px-4 pb-4 pt-16 text-center sm:px-6 sm:pt-24 lg:px-8">
          <div className="mx-auto max-w-3xl animate-fade-in">
            <h1 className="text-4xl font-extrabold tracking-tight text-[var(--dgr-text)] sm:text-5xl">
              Simple, Transparent Pricing
            </h1>
            <p className="mx-auto mt-4 max-w-xl text-lg text-[var(--dgr-text-secondary)]">
              Start free with our Academic tier. Scale as your research grows.
            </p>

            {/* Billing Toggle */}
            <div className="mt-10 flex items-center justify-center gap-3">
              <span
                className={`text-sm font-medium ${
                  !annual
                    ? "text-[var(--dgr-text)]"
                    : "text-[var(--dgr-text-secondary)]"
                }`}
              >
                Monthly
              </span>
              <button
                type="button"
                role="switch"
                aria-checked={annual}
                onClick={() => setAnnual(!annual)}
                className={`relative inline-flex h-7 w-12 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 focus:outline-none ${
                  annual ? "bg-accent-500" : "bg-surface-300 dark:bg-surface-600"
                }`}
              >
                <span
                  className={`pointer-events-none inline-block h-6 w-6 transform rounded-full bg-white shadow ring-0 transition-transform duration-200 ${
                    annual ? "translate-x-5" : "translate-x-0"
                  }`}
                />
              </button>
              <span
                className={`text-sm font-medium ${
                  annual
                    ? "text-[var(--dgr-text)]"
                    : "text-[var(--dgr-text-secondary)]"
                }`}
              >
                Annual
              </span>
              {annual && (
                <span className="animate-fade-in rounded-full bg-accent-100 px-2 py-0.5 text-xs font-bold text-accent-700 dark:bg-accent-900/40 dark:text-accent-300">
                  Save 10%
                </span>
              )}
            </div>
          </div>
        </section>

        {/* Tier Cards */}
        <section className="px-4 pb-20 pt-10 sm:px-6 lg:px-8">
          <div className="mx-auto grid max-w-6xl gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {TIERS.map((tier) => (
              <div
                key={tier.name}
                className={`animate-slide-up relative flex flex-col rounded-2xl border p-6 ${
                  tier.highlighted
                    ? "border-accent-500 bg-[var(--dgr-bg-secondary)] shadow-lg ring-1 ring-accent-500"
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
                <div className="mt-5">
                  <span className="text-3xl font-extrabold text-[var(--dgr-text)]">
                    {annual ? tier.annualPrice : tier.monthlyPrice}
                  </span>
                  {tier.monthlyPrice !== "Custom" && (
                    <span className="text-sm text-[var(--dgr-text-secondary)]">
                      /mo
                    </span>
                  )}
                </div>
                {annual &&
                  tier.monthlyPrice !== "Custom" &&
                  tier.monthlyPrice !== "$0" && (
                    <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
                      {tier.annualTotal} billed annually
                    </p>
                  )}
                <div className="mt-5 space-y-1.5 border-t border-[var(--dgr-border)] pt-5 text-sm text-[var(--dgr-text-secondary)]">
                  <p className="font-medium text-[var(--dgr-text)]">
                    {tier.credits}
                  </p>
                  <p>{tier.seats}</p>
                  <p>{tier.projects}</p>
                </div>
                <ul className="mt-5 flex-1 space-y-2.5">
                  {tier.highlights.map((item) => (
                    <li
                      key={item}
                      className="flex items-start gap-2 text-sm text-[var(--dgr-text-secondary)]"
                    >
                      <Check className="mt-0.5 h-4 w-4 flex-shrink-0 text-accent-500" />
                      {item}
                    </li>
                  ))}
                </ul>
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
        </section>

        {/* Feature Comparison Table */}
        <section className="border-y border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-4 py-20 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-6xl">
            <h2 className="text-center text-2xl font-extrabold tracking-tight text-[var(--dgr-text)] sm:text-3xl">
              Detailed Feature Comparison
            </h2>
            <div className="mt-12 overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead>
                  <tr className="border-b border-[var(--dgr-border)]">
                    <th className="pb-4 pr-4 text-sm font-bold text-[var(--dgr-text)]">
                      Feature
                    </th>
                    <th className="pb-4 text-center text-sm font-bold text-[var(--dgr-text)]">
                      Academic
                    </th>
                    <th className="pb-4 text-center text-sm font-bold text-[var(--dgr-text)]">
                      Starter
                    </th>
                    <th className="pb-4 text-center text-sm font-bold text-accent-600">
                      Professional
                    </th>
                    <th className="pb-4 text-center text-sm font-bold text-[var(--dgr-text)]">
                      Enterprise
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {COMPARISON.map((category) => (
                    <>
                      <tr key={`cat-${category.name}`}>
                        <td
                          colSpan={5}
                          className="pb-2 pt-6 text-xs font-bold uppercase tracking-wider text-[var(--dgr-text-secondary)]"
                        >
                          {category.name}
                        </td>
                      </tr>
                      {category.features.map((feature) => (
                        <tr
                          key={feature.name}
                          className="border-b border-[var(--dgr-border)]/50"
                        >
                          <td className="py-3 pr-4 text-sm text-[var(--dgr-text)]">
                            {feature.name}
                          </td>
                          <td className="py-3 text-center">
                            <CellValue value={feature.academic} />
                          </td>
                          <td className="py-3 text-center">
                            <CellValue value={feature.starter} />
                          </td>
                          <td className="py-3 text-center">
                            <CellValue value={feature.professional} />
                          </td>
                          <td className="py-3 text-center">
                            <CellValue value={feature.enterprise} />
                          </td>
                        </tr>
                      ))}
                    </>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>

        {/* AI Credits Pricing */}
        <section className="px-4 py-20 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-3xl">
            <h2 className="text-center text-2xl font-extrabold tracking-tight text-[var(--dgr-text)] sm:text-3xl">
              AI Credits Pricing
            </h2>
            <p className="mx-auto mt-4 max-w-xl text-center text-base text-[var(--dgr-text-secondary)]">
              Credits are consumed per operation based on computational
              resources. Costs range from $0.10 to $5.00 per operation.
            </p>
            <div className="mt-10 overflow-hidden rounded-xl border border-[var(--dgr-border)]">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-[var(--dgr-bg-secondary)]">
                    <th className="px-5 py-3 text-left text-sm font-bold text-[var(--dgr-text)]">
                      Operation
                    </th>
                    <th className="px-5 py-3 text-right text-sm font-bold text-[var(--dgr-text)]">
                      Credit Cost
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {CREDIT_PRICING.map((item, i) => (
                    <tr
                      key={item.operation}
                      className={`border-t border-[var(--dgr-border)]/50 ${
                        i % 2 === 0
                          ? "bg-[var(--dgr-bg)]"
                          : "bg-[var(--dgr-bg-secondary)]"
                      }`}
                    >
                      <td className="px-5 py-3 text-[var(--dgr-text)]">
                        {item.operation}
                      </td>
                      <td className="px-5 py-3 text-right font-semibold text-[var(--dgr-text)]">
                        {item.cost}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-4 text-center text-xs text-[var(--dgr-text-secondary)]">
              Additional credit packs can be purchased on-demand. Volume
              discounts available for Enterprise customers.
            </p>
          </div>
        </section>

        {/* FAQ Section */}
        <section className="border-y border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-4 py-20 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-3xl">
            <h2 className="text-center text-2xl font-extrabold tracking-tight text-[var(--dgr-text)] sm:text-3xl">
              Frequently Asked Questions
            </h2>
            <div className="mt-10">
              {FAQ_ITEMS.map((item) => (
                <FAQItem
                  key={item.question}
                  question={item.question}
                  answer={item.answer}
                />
              ))}
            </div>
          </div>
        </section>

        {/* CTA Section */}
        <section className="px-4 py-20 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-3xl animate-fade-in text-center">
            <h2 className="text-3xl font-extrabold tracking-tight text-[var(--dgr-text)] sm:text-4xl">
              Ready to get started?
            </h2>
            <p className="mx-auto mt-4 max-w-xl text-lg text-[var(--dgr-text-secondary)]">
              Join hundreds of researchers using Deep Genome Research to
              accelerate discovery.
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
            <div className="lg:col-span-1">
              <Link href="/" className="flex items-center gap-2">
                <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent-500 text-xs font-bold text-white">
                  DG
                </div>
                <span className="text-sm font-bold text-[var(--dgr-text)]">
                  Deep Genome Research
                </span>
              </Link>
              <p className="mt-3 text-xs leading-relaxed text-[var(--dgr-text-secondary)]">
                AI-native bioinformatics platform for the next generation of
                genomic research.
              </p>
            </div>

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
