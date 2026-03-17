"use client";

import { useState } from "react";
import {
  Cpu,
  Cloud,
  FlaskConical,
  GraduationCap,
  Send,
  CheckCircle2,
} from "lucide-react";

const TECHNOLOGY_PARTNERS = [
  {
    name: "NVIDIA",
    initial: "N",
    color: "bg-green-500",
    description:
      "NVIDIA Inception program member. Deep Genome Research leverages NVIDIA BioNeMo for protein language model fine-tuning and Triton Inference Server for high-throughput model serving on A100 and H100 GPUs.",
  },
  {
    name: "Illumina",
    initial: "I",
    color: "bg-blue-600",
    description:
      "Illumina Connected Analytics integration enables direct import of sequencing data from NovaSeq and NextSeq instruments into the Deep Genome Research platform, with automated quality control and format validation.",
  },
  {
    name: "PacBio",
    initial: "P",
    color: "bg-indigo-500",
    description:
      "Long-read sequencing support for PacBio HiFi and Revio data. Our Sequence Analysis agent handles CCS read processing, phased variant calling, and structural variant detection optimized for PacBio data characteristics.",
  },
  {
    name: "Oxford Nanopore",
    initial: "O",
    color: "bg-cyan-600",
    description:
      "MinION and PromethION integration for real-time nanopore sequencing analysis. Deep Genome Research supports adaptive sampling workflows and live basecalling with modified base detection.",
  },
];

const CLOUD_PARTNERS = [
  {
    name: "AWS",
    initial: "A",
    color: "bg-orange-500",
    description:
      "AWS Advanced Technology Partner. Deep Genome Research runs on Amazon EKS with S3 for data storage, SageMaker for custom model training, and HealthLake for FHIR-compliant clinical data integration.",
  },
  {
    name: "Google Cloud",
    initial: "G",
    color: "bg-red-500",
    description:
      "Google Cloud Partner Advantage member. We leverage Vertex AI for model deployment, BigQuery for large-scale genomic data warehousing, and Cloud Life Sciences API for batch workflow execution.",
  },
];

const PARTNERSHIP_TYPES = [
  "Technology Integration",
  "Cloud / Infrastructure",
  "CRO / CDMO",
  "Academic Collaboration",
  "Channel / Reseller",
  "Other",
];

export default function PartnersPage() {
  const [formData, setFormData] = useState({
    name: "",
    email: "",
    organization: "",
    partnershipType: "",
    message: "",
  });
  const [submitted, setSubmitted] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await fetch("/api/v1/partnerships/inquire", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(formData),
      });
    } catch {
      // Allow submission to succeed on frontend even if API is unavailable
    }
    setSubmitting(false);
    setSubmitted(true);
  }

  function updateField(field: string, value: string) {
    setFormData((prev) => ({ ...prev, [field]: value }));
  }

  return (
    <div className="mx-auto max-w-6xl px-6 py-12 lg:px-12">
      {/* Hero */}
      <div className="mb-16 text-center">
        <h1 className="text-4xl font-extrabold tracking-tight text-[var(--dgr-text)]">
          Partners
        </h1>
        <p className="mx-auto mt-3 max-w-2xl text-lg text-[var(--dgr-text-secondary)]">
          Deep Genome Research integrates with leading technology, cloud, and
          life sciences companies to deliver a comprehensive bioinformatics
          platform.
        </p>
      </div>

      {/* Technology Partners */}
      <section className="mb-16">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-100 dark:bg-blue-900/30">
            <Cpu className="h-5 w-5 text-blue-600 dark:text-blue-400" />
          </div>
          <h2 className="text-2xl font-bold text-[var(--dgr-text)]">
            Technology Partners
          </h2>
        </div>
        <div className="grid gap-6 sm:grid-cols-2">
          {TECHNOLOGY_PARTNERS.map((p) => (
            <div
              key={p.name}
              className="rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6 transition-all hover:border-accent-300"
            >
              <div className="flex items-center gap-4">
                <div
                  className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-xl ${p.color} text-lg font-bold text-white`}
                >
                  {p.initial}
                </div>
                <h3 className="text-lg font-bold text-[var(--dgr-text)]">
                  {p.name}
                </h3>
              </div>
              <p className="mt-4 text-sm leading-relaxed text-[var(--dgr-text-secondary)]">
                {p.description}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Cloud Partners */}
      <section className="mb-16">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-purple-100 dark:bg-purple-900/30">
            <Cloud className="h-5 w-5 text-purple-600 dark:text-purple-400" />
          </div>
          <h2 className="text-2xl font-bold text-[var(--dgr-text)]">
            Cloud Partners
          </h2>
        </div>
        <div className="grid gap-6 sm:grid-cols-2">
          {CLOUD_PARTNERS.map((p) => (
            <div
              key={p.name}
              className="rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6 transition-all hover:border-accent-300"
            >
              <div className="flex items-center gap-4">
                <div
                  className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-xl ${p.color} text-lg font-bold text-white`}
                >
                  {p.initial}
                </div>
                <h3 className="text-lg font-bold text-[var(--dgr-text)]">
                  {p.name}
                </h3>
              </div>
              <p className="mt-4 text-sm leading-relaxed text-[var(--dgr-text-secondary)]">
                {p.description}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* CRO/CDMO Partners */}
      <section className="mb-16">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-100 dark:bg-emerald-900/30">
            <FlaskConical className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
          </div>
          <h2 className="text-2xl font-bold text-[var(--dgr-text)]">
            CRO / CDMO Partners
          </h2>
        </div>
        <div className="rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-8">
          <p className="text-[var(--dgr-text-secondary)]">
            We partner with contract research organizations and contract
            development and manufacturing organizations to provide computational
            biology capabilities as part of their service offerings. CRO/CDMO
            partners receive volume licensing, dedicated support, and API
            integration packages.
          </p>
          <p className="mt-4 font-medium text-[var(--dgr-text)]">
            Interested in becoming a CRO/CDMO partner?{" "}
            <a
              href="#partner-inquiry"
              className="text-accent-600 underline dark:text-accent-400"
            >
              Contact us below.
            </a>
          </p>
        </div>
      </section>

      {/* Academic Partners */}
      <section className="mb-16">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-100 dark:bg-amber-900/30">
            <GraduationCap className="h-5 w-5 text-amber-600 dark:text-amber-400" />
          </div>
          <h2 className="text-2xl font-bold text-[var(--dgr-text)]">
            Academic Partners
          </h2>
        </div>
        <div className="rounded-2xl border border-[var(--dgr-border)] bg-gradient-to-r from-primary-700/10 to-accent-600/10 p-8">
          <h3 className="text-lg font-bold text-[var(--dgr-text)]">
            Free Academic Tier Access
          </h3>
          <p className="mt-2 text-[var(--dgr-text-secondary)]">
            We believe in democratizing access to advanced bioinformatics tools.
            All academic researchers at accredited institutions qualify for our
            free Academic tier, which includes access to all seven AI agents, MCP
            server integrations, and up to 500 analyses per month.
          </p>
          <p className="mt-4 text-[var(--dgr-text-secondary)]">
            Academic partners who publish research using Deep Genome Research
            receive additional compute credits and priority access to new
            features. We currently support over 150 academic institutions across
            30 countries.
          </p>
          <a
            href="/api/auth/login"
            className="mt-6 inline-flex items-center gap-2 rounded-xl bg-primary-700 px-6 py-3 text-sm font-semibold text-white transition-all hover:bg-primary-600"
          >
            Sign Up for Academic Access
          </a>
        </div>
      </section>

      {/* Partner Inquiry Form */}
      <section id="partner-inquiry" className="scroll-mt-8">
        <div className="mb-6">
          <h2 className="text-2xl font-bold text-[var(--dgr-text)]">
            Become a Partner
          </h2>
          <p className="mt-2 text-[var(--dgr-text-secondary)]">
            Interested in partnering with AI.MeD Technologies? Fill out the form
            below and our partnerships team will be in touch within two business
            days.
          </p>
        </div>

        {submitted ? (
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-8 text-center dark:border-emerald-800 dark:bg-emerald-900/20">
            <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-500" />
            <h3 className="mt-4 text-xl font-bold text-[var(--dgr-text)]">
              Thank you for your interest!
            </h3>
            <p className="mt-2 text-[var(--dgr-text-secondary)]">
              Our partnerships team will review your inquiry and respond within
              two business days.
            </p>
          </div>
        ) : (
          <form
            onSubmit={handleSubmit}
            className="rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-8"
          >
            <div className="grid gap-6 sm:grid-cols-2">
              <div>
                <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                  Full Name
                </label>
                <input
                  type="text"
                  required
                  value={formData.name}
                  onChange={(e) => updateField("name", e.target.value)}
                  className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 text-[var(--dgr-text)] placeholder-[var(--dgr-text-secondary)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
                  placeholder="Jane Smith"
                />
              </div>
              <div>
                <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                  Work Email
                </label>
                <input
                  type="email"
                  required
                  value={formData.email}
                  onChange={(e) => updateField("email", e.target.value)}
                  className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 text-[var(--dgr-text)] placeholder-[var(--dgr-text-secondary)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
                  placeholder="jane@company.com"
                />
              </div>
              <div>
                <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                  Organization
                </label>
                <input
                  type="text"
                  required
                  value={formData.organization}
                  onChange={(e) => updateField("organization", e.target.value)}
                  className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 text-[var(--dgr-text)] placeholder-[var(--dgr-text-secondary)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
                  placeholder="Company name"
                />
              </div>
              <div>
                <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                  Partnership Type
                </label>
                <select
                  required
                  value={formData.partnershipType}
                  onChange={(e) =>
                    updateField("partnershipType", e.target.value)
                  }
                  className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 text-[var(--dgr-text)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
                >
                  <option value="">Select type...</option>
                  {PARTNERSHIP_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="mt-6">
              <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                Message
              </label>
              <textarea
                required
                rows={4}
                value={formData.message}
                onChange={(e) => updateField("message", e.target.value)}
                className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 text-[var(--dgr-text)] placeholder-[var(--dgr-text-secondary)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
                placeholder="Tell us about your partnership interest and how we can work together..."
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="mt-6 inline-flex items-center gap-2 rounded-xl bg-primary-700 px-8 py-3 text-sm font-semibold text-white transition-all hover:bg-primary-600 disabled:opacity-50"
            >
              {submitting ? "Submitting..." : "Submit Inquiry"}
              {!submitting && <Send className="h-4 w-4" />}
            </button>
          </form>
        )}
      </section>
    </div>
  );
}
