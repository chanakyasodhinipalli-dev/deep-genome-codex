import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { Providers } from "@/components/Providers";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-inter",
});

export const metadata: Metadata = {
  title: "Deep Genome Research",
  description:
    "AI-native bioinformatics platform for genomic and proteomic research. Powered by agentic AI agents, MCP integration, and RAG-powered analysis.",
  keywords: [
    "bioinformatics",
    "genomics",
    "proteomics",
    "AI",
    "deep genome",
    "research",
  ],
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={inter.variable}>
      <body className="min-h-screen font-sans antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
