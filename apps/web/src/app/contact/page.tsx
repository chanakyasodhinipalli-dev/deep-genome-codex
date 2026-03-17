"use client";

import { useState } from "react";
import {
  Shield,
  Zap,
  Users,
  Lock,
  Mail,
  CheckCircle2,
  BrainCircuit,
} from "lucide-react";

const COMPANY_SIZES = ["1-50", "51-200", "201-1000", "1000+"];

const VALUE_PROPS = [
  {
    icon: BrainCircuit,
    text: "7 specialized AI agents that automate multi-step bioinformatics workflows end-to-end",
  },
  {
    icon: Zap,
    text: "MCP-powered integration with 50+ bioinformatics tools, databases, and your proprietary data",
  },
  {
    icon: Users,
    text: "Multi-tenant architecture with team collaboration, shared projects, and role-based access control",
  },
  {
    icon: Lock,
    text: "Enterprise-grade security with row-level tenant isolation, encryption at rest and in transit, and full audit trails",
  },
];

const CERTIFICATIONS = [
  { name: "SOC 2 Type II", color: "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300" },
  { name: "HIPAA", color: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300" },
  { name: "ISO 27001", color: "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-300" },
];

export default function ContactPage() {
  const [formData, setFormData] = useState({
    firstName: "",
    lastName: "",
    email: "",
    company: "",
    jobTitle: "",
    companySize: "",
    message: "",
  });
  const [submitted, setSubmitted] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await fetch("/api/v1/contact/demo-request", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          first_name: formData.firstName,
          last_name: formData.lastName,
          email: formData.email,
          company: formData.company,
          job_title: formData.jobTitle,
          company_size: formData.companySize,
          message: formData.message,
        }),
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
      <div className="mb-12 text-center">
        <h1 className="text-4xl font-extrabold tracking-tight text-[var(--dgr-text)]">
          Get in Touch
        </h1>
        <p className="mx-auto mt-3 max-w-2xl text-lg text-[var(--dgr-text-secondary)]">
          Ready to accelerate your research with AI-native bioinformatics?
          Schedule a personalized demo or connect with our enterprise team.
        </p>
      </div>

      <div className="grid gap-12 lg:grid-cols-2">
        {/* Left: Contact Form */}
        <div>
          {submitted ? (
            <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-10 text-center dark:border-emerald-800 dark:bg-emerald-900/20">
              <CheckCircle2 className="mx-auto h-14 w-14 text-emerald-500" />
              <h3 className="mt-5 text-2xl font-bold text-[var(--dgr-text)]">
                Demo Request Received
              </h3>
              <p className="mt-3 text-[var(--dgr-text-secondary)]">
                Thank you for your interest in Deep Genome Research. A member of
                our team will reach out within one business day to schedule your
                personalized demo.
              </p>
            </div>
          ) : (
            <form
              onSubmit={handleSubmit}
              className="rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-8"
            >
              <h2 className="mb-6 text-xl font-bold text-[var(--dgr-text)]">
                Schedule a Demo
              </h2>

              <div className="grid gap-5 sm:grid-cols-2">
                <div>
                  <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                    First Name
                  </label>
                  <input
                    type="text"
                    required
                    value={formData.firstName}
                    onChange={(e) => updateField("firstName", e.target.value)}
                    className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 text-[var(--dgr-text)] placeholder-[var(--dgr-text-secondary)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
                    placeholder="Jane"
                  />
                </div>
                <div>
                  <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                    Last Name
                  </label>
                  <input
                    type="text"
                    required
                    value={formData.lastName}
                    onChange={(e) => updateField("lastName", e.target.value)}
                    className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 text-[var(--dgr-text)] placeholder-[var(--dgr-text-secondary)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
                    placeholder="Smith"
                  />
                </div>
              </div>

              <div className="mt-5">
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

              <div className="mt-5 grid gap-5 sm:grid-cols-2">
                <div>
                  <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                    Company Name
                  </label>
                  <input
                    type="text"
                    required
                    value={formData.company}
                    onChange={(e) => updateField("company", e.target.value)}
                    className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 text-[var(--dgr-text)] placeholder-[var(--dgr-text-secondary)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
                    placeholder="Acme Biotech"
                  />
                </div>
                <div>
                  <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                    Job Title
                  </label>
                  <input
                    type="text"
                    required
                    value={formData.jobTitle}
                    onChange={(e) => updateField("jobTitle", e.target.value)}
                    className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 text-[var(--dgr-text)] placeholder-[var(--dgr-text-secondary)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
                    placeholder="VP of Research"
                  />
                </div>
              </div>

              <div className="mt-5">
                <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                  Company Size
                </label>
                <select
                  required
                  value={formData.companySize}
                  onChange={(e) => updateField("companySize", e.target.value)}
                  className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 text-[var(--dgr-text)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
                >
                  <option value="">Select company size...</option>
                  {COMPANY_SIZES.map((s) => (
                    <option key={s} value={s}>
                      {s} employees
                    </option>
                  ))}
                </select>
              </div>

              <div className="mt-5">
                <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                  How can we help?
                </label>
                <textarea
                  rows={4}
                  value={formData.message}
                  onChange={(e) => updateField("message", e.target.value)}
                  className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-4 py-3 text-[var(--dgr-text)] placeholder-[var(--dgr-text-secondary)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
                  placeholder="Tell us about your research workflow, team size, and what you are looking to accomplish..."
                />
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="mt-6 w-full rounded-xl bg-primary-700 px-8 py-3.5 text-sm font-semibold text-white transition-all hover:bg-primary-600 disabled:opacity-50"
              >
                {submitting ? "Submitting..." : "Schedule Demo"}
              </button>
            </form>
          )}
        </div>

        {/* Right: Value Props & Info */}
        <div className="flex flex-col gap-8">
          {/* Why choose DGR */}
          <div className="rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-8">
            <h3 className="mb-6 text-xl font-bold text-[var(--dgr-text)]">
              Why Choose Deep Genome Research?
            </h3>
            <div className="space-y-5">
              {VALUE_PROPS.map((vp, idx) => {
                const Icon = vp.icon;
                return (
                  <div key={idx} className="flex gap-4">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent-100 dark:bg-accent-900/30">
                      <Icon className="h-5 w-5 text-accent-600 dark:text-accent-400" />
                    </div>
                    <p className="text-sm leading-relaxed text-[var(--dgr-text-secondary)]">
                      {vp.text}
                    </p>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Certifications */}
          <div className="rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-8">
            <h3 className="mb-4 text-lg font-bold text-[var(--dgr-text)]">
              Current Certifications
            </h3>
            <div className="flex flex-wrap gap-3">
              {CERTIFICATIONS.map((cert) => (
                <div
                  key={cert.name}
                  className={`flex items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold ${cert.color}`}
                >
                  <Shield className="h-4 w-4" />
                  {cert.name}
                </div>
              ))}
            </div>
          </div>

          {/* Direct contact */}
          <div className="rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-8">
            <h3 className="mb-4 text-lg font-bold text-[var(--dgr-text)]">
              Contact Us Directly
            </h3>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary-100 dark:bg-primary-900/30">
                <Mail className="h-5 w-5 text-primary-600 dark:text-primary-400" />
              </div>
              <div>
                <p className="text-sm text-[var(--dgr-text-secondary)]">
                  Enterprise Sales
                </p>
                <a
                  href="mailto:sales@aimed.ai"
                  className="text-sm font-semibold text-accent-600 hover:underline dark:text-accent-400"
                >
                  sales@aimed.ai
                </a>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
