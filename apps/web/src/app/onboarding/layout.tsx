import { Dna } from "lucide-react";

export default function OnboardingLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-h-screen flex-col bg-[var(--dgr-bg)]">
      <header className="flex items-center justify-center px-6 py-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent-500 font-bold text-white">
            DG
          </div>
          <span className="text-lg font-bold text-[var(--dgr-text)]">
            Deep Genome Research
          </span>
        </div>
      </header>
      <main className="flex flex-1 items-start justify-center px-4 py-8">
        {children}
      </main>
    </div>
  );
}
