"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import {
  Upload,
  MessageSquare,
  BrainCircuit,
  FileText,
  Check,
  ChevronRight,
  Rocket,
} from "lucide-react";
import { apiClient } from "@/lib/api/client";

const ROLES = [
  "Principal Investigator",
  "Postdoc / Research Scientist",
  "Graduate Student",
  "Bioinformatics Engineer",
  "Other",
] as const;

const ORG_TYPES = [
  "University/Academic",
  "Biotech Startup (1-50)",
  "Mid-size Biotech (50-500)",
  "Pharmaceutical (500+)",
  "Hospital/Clinical",
  "Government/Non-profit",
] as const;

const RESEARCH_AREAS = [
  "Genomics",
  "Proteomics",
  "Structural Biology",
  "Drug Discovery",
  "Oncology",
  "Rare Diseases",
  "Immunology",
  "Neuroscience",
  "Agriculture",
  "Metagenomics",
] as const;

const ORGANISMS = [
  "Human (Homo sapiens)",
  "Mouse (Mus musculus)",
  "Rat (Rattus norvegicus)",
  "Zebrafish (Danio rerio)",
  "Drosophila (D. melanogaster)",
  "C. elegans",
  "Arabidopsis thaliana",
  "E. coli",
  "S. cerevisiae",
  "Other",
] as const;

const TOUR_ITEMS = [
  {
    icon: Upload,
    title: "Upload your data",
    description:
      "Drag and drop FASTA, VCF, BAM, and other standard bioinformatics files. We auto-detect formats and validate integrity on upload.",
    color: "bg-blue-100 dark:bg-blue-900/30 text-blue-600 dark:text-blue-400",
  },
  {
    icon: MessageSquare,
    title: "Ask questions",
    description:
      "Use the RAG-powered chatbot on the right panel to query your data in natural language. It retrieves context from your private datasets.",
    color:
      "bg-accent-100 dark:bg-accent-900/30 text-accent-600 dark:text-accent-400",
  },
  {
    icon: BrainCircuit,
    title: "Run analyses",
    description:
      "Our 7 specialized AI agents plan and execute multi-step workflows: sequence analysis, structure prediction, pathway mapping, and more.",
    color:
      "bg-purple-100 dark:bg-purple-900/30 text-purple-600 dark:text-purple-400",
  },
  {
    icon: FileText,
    title: "Generate reports",
    description:
      "Combine results into publication-ready reports with figures, citations, and reasoning traces. Export to PDF, DOCX, or LaTeX.",
    color:
      "bg-emerald-100 dark:bg-emerald-900/30 text-emerald-600 dark:text-emerald-400",
  },
];

interface OnboardingData {
  role: string;
  orgName: string;
  orgType: string;
  researchAreas: string[];
  projectName: string;
  projectDescription: string;
  primaryOrganism: string;
}

export default function OnboardingPage() {
  const router = useRouter();
  const [step, setStep] = useState(1);
  const [submitting, setSubmitting] = useState(false);

  const [data, setData] = useState<OnboardingData>({
    role: "",
    orgName: "",
    orgType: "",
    researchAreas: [],
    projectName: "",
    projectDescription: "",
    primaryOrganism: "",
  });

  const totalSteps = 5;

  function toggleResearchArea(area: string) {
    setData((prev) => ({
      ...prev,
      researchAreas: prev.researchAreas.includes(area)
        ? prev.researchAreas.filter((a) => a !== area)
        : [...prev.researchAreas, area],
    }));
  }

  function canProceed(): boolean {
    switch (step) {
      case 1:
        return data.role !== "";
      case 2:
        return data.orgName.trim() !== "" && data.orgType !== "";
      case 3:
        return data.projectName.trim() !== "";
      case 4:
        return true;
      case 5:
        return true;
      default:
        return false;
    }
  }

  async function handleComplete() {
    setSubmitting(true);
    try {
      await apiClient.post("/api/v1/onboarding/complete", {
        role: data.role,
        organization_name: data.orgName,
        organization_type: data.orgType,
        research_areas: data.researchAreas,
        project_name: data.projectName,
        project_description: data.projectDescription,
        primary_organism: data.primaryOrganism,
      });
    } catch {
      // Continue to dashboard even if the API call fails during early development
    } finally {
      setSubmitting(false);
      router.push("/dashboard");
    }
  }

  function handleNext() {
    if (step < totalSteps) {
      setStep(step + 1);
    }
  }

  function handleSkip() {
    router.push("/dashboard");
  }

  return (
    <div className="w-full max-w-2xl">
      {/* Progress indicator */}
      <div className="mb-8">
        <div className="mb-2 flex items-center justify-between text-sm text-[var(--dgr-text-secondary)]">
          <span>Step {step} of {totalSteps}</span>
          <button
            onClick={handleSkip}
            className="text-[var(--dgr-text-secondary)] underline transition-colors hover:text-[var(--dgr-text)]"
          >
            Skip
          </button>
        </div>
        <div className="h-2 overflow-hidden rounded-full bg-[var(--dgr-bg-secondary)]">
          <div
            className="h-full rounded-full bg-accent-500 transition-all duration-500"
            style={{ width: `${(step / totalSteps) * 100}%` }}
          />
        </div>
      </div>

      {/* Step 1: Welcome & Role Selection */}
      {step === 1 && (
        <div className="animate-fade-in">
          <h1 className="text-3xl font-extrabold tracking-tight text-[var(--dgr-text)]">
            Welcome to Deep Genome Research
          </h1>
          <p className="mt-3 text-[var(--dgr-text-secondary)]">
            Let us personalize your experience. What best describes your role?
          </p>
          <div className="mt-8 space-y-3">
            {ROLES.map((role) => (
              <button
                key={role}
                onClick={() => setData((prev) => ({ ...prev, role }))}
                className={`flex w-full items-center gap-4 rounded-xl border px-5 py-4 text-left transition-all ${
                  data.role === role
                    ? "border-accent-500 bg-accent-50 dark:bg-accent-900/20"
                    : "border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] hover:border-accent-300"
                }`}
              >
                <div
                  className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2 ${
                    data.role === role
                      ? "border-accent-500 bg-accent-500"
                      : "border-[var(--dgr-border)]"
                  }`}
                >
                  {data.role === role && (
                    <Check className="h-3 w-3 text-white" />
                  )}
                </div>
                <span className="font-medium text-[var(--dgr-text)]">
                  {role}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Step 2: Organization Setup */}
      {step === 2 && (
        <div className="animate-fade-in">
          <h1 className="text-3xl font-extrabold tracking-tight text-[var(--dgr-text)]">
            Your Organization
          </h1>
          <p className="mt-3 text-[var(--dgr-text-secondary)]">
            Tell us about where you work so we can tailor collaboration features.
          </p>

          <div className="mt-8 space-y-6">
            <div>
              <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                Organization Name
              </label>
              <input
                type="text"
                value={data.orgName}
                onChange={(e) =>
                  setData((prev) => ({ ...prev, orgName: e.target.value }))
                }
                placeholder="e.g., Stanford University, Genentech"
                className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-4 py-3 text-[var(--dgr-text)] placeholder-[var(--dgr-text-secondary)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
              />
            </div>

            <div>
              <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                Organization Type
              </label>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {ORG_TYPES.map((type) => (
                  <button
                    key={type}
                    onClick={() =>
                      setData((prev) => ({ ...prev, orgType: type }))
                    }
                    className={`rounded-xl border px-4 py-3 text-left text-sm transition-all ${
                      data.orgType === type
                        ? "border-accent-500 bg-accent-50 font-medium dark:bg-accent-900/20"
                        : "border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] hover:border-accent-300"
                    }`}
                  >
                    <span className="text-[var(--dgr-text)]">{type}</span>
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                Research Focus Areas
              </label>
              <div className="flex flex-wrap gap-2">
                {RESEARCH_AREAS.map((area) => (
                  <button
                    key={area}
                    onClick={() => toggleResearchArea(area)}
                    className={`rounded-full border px-4 py-2 text-sm transition-all ${
                      data.researchAreas.includes(area)
                        ? "border-accent-500 bg-accent-500 font-medium text-white"
                        : "border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] text-[var(--dgr-text)] hover:border-accent-300"
                    }`}
                  >
                    {area}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Step 3: First Project */}
      {step === 3 && (
        <div className="animate-fade-in">
          <h1 className="text-3xl font-extrabold tracking-tight text-[var(--dgr-text)]">
            Create Your First Project
          </h1>
          <p className="mt-3 text-[var(--dgr-text-secondary)]">
            Projects organize your datasets, analyses, and reports. You can
            create more later.
          </p>

          <div className="mt-8 space-y-6">
            <div>
              <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                Project Name
              </label>
              <input
                type="text"
                value={data.projectName}
                onChange={(e) =>
                  setData((prev) => ({
                    ...prev,
                    projectName: e.target.value,
                  }))
                }
                placeholder="e.g., BRCA1 Variant Analysis, COVID Spike Protein Study"
                className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-4 py-3 text-[var(--dgr-text)] placeholder-[var(--dgr-text-secondary)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
              />
            </div>

            <div>
              <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                Project Description{" "}
                <span className="font-normal text-[var(--dgr-text-secondary)]">
                  (optional)
                </span>
              </label>
              <textarea
                value={data.projectDescription}
                onChange={(e) =>
                  setData((prev) => ({
                    ...prev,
                    projectDescription: e.target.value,
                  }))
                }
                rows={3}
                placeholder="Briefly describe what you plan to investigate..."
                className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-4 py-3 text-[var(--dgr-text)] placeholder-[var(--dgr-text-secondary)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
              />
            </div>

            <div>
              <label className="mb-2 block text-sm font-medium text-[var(--dgr-text)]">
                Primary Organism
              </label>
              <select
                value={data.primaryOrganism}
                onChange={(e) =>
                  setData((prev) => ({
                    ...prev,
                    primaryOrganism: e.target.value,
                  }))
                }
                className="w-full rounded-xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] px-4 py-3 text-[var(--dgr-text)] focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/20"
              >
                <option value="">Select an organism...</option>
                {ORGANISMS.map((org) => (
                  <option key={org} value={org}>
                    {org}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>
      )}

      {/* Step 4: Quick Tour */}
      {step === 4 && (
        <div className="animate-fade-in">
          <h1 className="text-3xl font-extrabold tracking-tight text-[var(--dgr-text)]">
            Quick Tour
          </h1>
          <p className="mt-3 text-[var(--dgr-text-secondary)]">
            Here is how Deep Genome Research accelerates your work.
          </p>

          <div className="mt-8 grid grid-cols-1 gap-4 sm:grid-cols-2">
            {TOUR_ITEMS.map((item, idx) => {
              const Icon = item.icon;
              return (
                <div
                  key={idx}
                  className="rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-6"
                >
                  <div
                    className={`flex h-12 w-12 items-center justify-center rounded-xl ${item.color}`}
                  >
                    <Icon className="h-6 w-6" />
                  </div>
                  <h3 className="mt-4 text-base font-bold text-[var(--dgr-text)]">
                    {item.title}
                  </h3>
                  <p className="mt-2 text-sm leading-relaxed text-[var(--dgr-text-secondary)]">
                    {item.description}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Step 5: Ready */}
      {step === 5 && (
        <div className="animate-fade-in text-center">
          <div className="mx-auto flex h-20 w-20 items-center justify-center rounded-full bg-accent-100 dark:bg-accent-900/30">
            <Rocket className="h-10 w-10 text-accent-600 dark:text-accent-400" />
          </div>
          <h1 className="mt-6 text-3xl font-extrabold tracking-tight text-[var(--dgr-text)]">
            You&apos;re All Set!
          </h1>
          <p className="mt-3 text-lg text-[var(--dgr-text-secondary)]">
            Your workspace is configured and your first project is ready. Start
            uploading data or ask the AI assistant anything about your research.
          </p>

          <button
            onClick={handleComplete}
            disabled={submitting}
            className="mt-10 inline-flex items-center gap-2 rounded-xl bg-primary-700 px-10 py-4 text-base font-semibold text-white shadow-lg transition-all hover:bg-primary-600 hover:shadow-xl disabled:opacity-50"
          >
            {submitting ? "Setting up..." : "Go to Dashboard"}
            {!submitting && <ChevronRight className="h-5 w-5" />}
          </button>
        </div>
      )}

      {/* Navigation buttons (steps 1-4) */}
      {step < 5 && (
        <div className="mt-10 flex items-center justify-between">
          <button
            onClick={() => setStep(Math.max(1, step - 1))}
            disabled={step === 1}
            className="rounded-lg px-5 py-2.5 text-sm font-medium text-[var(--dgr-text-secondary)] transition-colors hover:text-[var(--dgr-text)] disabled:invisible"
          >
            Back
          </button>
          <button
            onClick={handleNext}
            disabled={!canProceed()}
            className="inline-flex items-center gap-2 rounded-xl bg-primary-700 px-8 py-3 text-sm font-semibold text-white transition-all hover:bg-primary-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Continue
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
      )}
    </div>
  );
}
