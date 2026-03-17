import type { DocsThemeConfig } from "nextra-theme-docs";

const config: DocsThemeConfig = {
  logo: <span style={{ fontWeight: 700 }}>Deep Genome Research</span>,
  project: {
    link: "https://github.com/AIMeD-ai/deep-genome-codex",
  },
  docsRepositoryBase:
    "https://github.com/AIMeD-ai/deep-genome-codex/tree/main/apps/docs",
  footer: {
    content: (
      <span>
        {new Date().getFullYear()} AI.MeD Technologies. All rights reserved.
      </span>
    ),
  },
  head: (
    <>
      <meta name="viewport" content="width=device-width, initial-scale=1.0" />
      <meta
        name="description"
        content="Deep Genome Research - Internal Documentation"
      />
      <title>Deep Genome Research Docs</title>
    </>
  ),
  sidebar: {
    defaultMenuCollapseLevel: 1,
    toggleButton: true,
  },
  toc: {
    backToTop: true,
  },
  useNextSeoProps() {
    return {
      titleTemplate: "%s - Deep Genome Docs",
    };
  },
};

export default config;
