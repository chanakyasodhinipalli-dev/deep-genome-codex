"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Dna } from "lucide-react";
import { LoadingScreen } from "@/components/shared/LoadingScreen";

export default function LoginPage() {
  const router = useRouter();

  useEffect(() => {
    // Redirect to Auth0 login endpoint
    router.replace("/api/auth/login");
  }, [router]);

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[var(--dgr-bg)]">
      <div className="w-full max-w-md animate-fade-in rounded-2xl border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] p-8 text-center shadow-lg">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-accent-500">
          <Dna className="h-7 w-7 text-white" />
        </div>
        <h1 className="mt-4 text-xl font-bold text-[var(--dgr-text)]">
          Deep Genome Research
        </h1>
        <p className="mt-2 text-sm text-[var(--dgr-text-secondary)]">
          Redirecting to secure login...
        </p>
        <LoadingScreen fullPage={false} message="Connecting to authentication provider..." />
        <a
          href="/api/auth/login"
          className="mt-4 inline-block text-sm font-medium text-accent-600 hover:underline dark:text-accent-400"
        >
          Click here if not redirected automatically
        </a>
      </div>
    </div>
  );
}
