export default function BlogLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-h-screen flex-col bg-[var(--dgr-bg)]">
      {/* Header */}
      <header className="flex items-center justify-between px-6 py-4 lg:px-12">
        <a href="/" className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent-500 font-bold text-white">
            DG
          </div>
          <span className="text-lg font-bold text-[var(--dgr-text)]">
            Deep Genome Research
          </span>
        </a>
        <nav className="hidden items-center gap-6 md:flex">
          <a
            href="/blog"
            className="text-sm font-medium text-[var(--dgr-text)] transition-colors hover:text-accent-500"
          >
            Blog
          </a>
          <a
            href="/case-studies"
            className="text-sm font-medium text-[var(--dgr-text-secondary)] transition-colors hover:text-[var(--dgr-text)]"
          >
            Case Studies
          </a>
          <a
            href="/partners"
            className="text-sm font-medium text-[var(--dgr-text-secondary)] transition-colors hover:text-[var(--dgr-text)]"
          >
            Partners
          </a>
          <a
            href="/contact"
            className="text-sm font-medium text-[var(--dgr-text-secondary)] transition-colors hover:text-[var(--dgr-text)]"
          >
            Contact
          </a>
          <a
            href="/api/auth/login"
            className="rounded-lg bg-primary-700 px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-primary-600"
          >
            Sign In
          </a>
        </nav>
      </header>

      <main className="flex-1">{children}</main>

      {/* Footer */}
      <footer className="border-t border-[var(--dgr-border)] px-6 py-8">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 sm:flex-row">
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent-500 text-sm font-bold text-white">
              DG
            </div>
            <span className="text-sm font-semibold text-[var(--dgr-text)]">
              Deep Genome Research
            </span>
          </div>
          <div className="flex gap-6 text-sm text-[var(--dgr-text-secondary)]">
            <a href="/blog" className="hover:text-[var(--dgr-text)]">Blog</a>
            <a href="/case-studies" className="hover:text-[var(--dgr-text)]">Case Studies</a>
            <a href="/partners" className="hover:text-[var(--dgr-text)]">Partners</a>
            <a href="/contact" className="hover:text-[var(--dgr-text)]">Contact</a>
          </div>
          <p className="text-sm text-[var(--dgr-text-secondary)]">
            &copy; {new Date().getFullYear()} AI.MeD Technologies
          </p>
        </div>
      </footer>
    </div>
  );
}
