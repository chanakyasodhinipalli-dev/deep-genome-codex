"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  FolderOpen,
  Database,
  Dna,
  Activity,
  Box,
  GitFork,
  FileBarChart,
  PanelLeftClose,
  PanelLeftOpen,
  Shield,
  Globe,
  ShieldCheck,
  Sparkles,
  Workflow,
  Microscope,
  Users,
  CreditCard,
  Code2,
  HeartPulse,
  Network,
  Cpu,
  FlaskConical,
  Stethoscope,
  Scissors,
  Building2,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAppStore } from "@/lib/stores/app-store";

const navItems = [
  { href: "/", icon: LayoutDashboard, label: "Dashboard" },
  { href: "/projects", icon: FolderOpen, label: "Projects" },
  { href: "/datasets", icon: Database, label: "Datasets" },
  { href: "/sequence", icon: Dna, label: "Sequence" },
  { href: "/analyses", icon: Activity, label: "Analyses" },
  { href: "/structures", icon: Box, label: "Structures" },
  { href: "/pathways", icon: GitFork, label: "Pathways" },
  { href: "/protein-design", icon: Sparkles, label: "Protein Design" },
  { href: "/pipelines", icon: Workflow, label: "Pipelines" },
  { href: "/genomics", icon: Microscope, label: "Genomics" },
  { href: "/scrna-seq", icon: Microscope, label: "scRNA-seq" },
  { href: "/crispr-design", icon: Scissors, label: "CRISPR Design" },
  { href: "/reports", icon: FileBarChart, label: "Reports" },
];

const enterpriseItems = [
  { href: "/federated-learning", icon: Network, label: "Federated Learning" },
  { href: "/finetuning", icon: Cpu, label: "Model Fine-tuning" },
  { href: "/wetlab", icon: FlaskConical, label: "Wet-lab Integration" },
  { href: "/clinical-trials", icon: Stethoscope, label: "Clinical Trials" },
];

const adminItems = [
  { href: "/audit", icon: Shield, label: "Audit Log" },
  { href: "/admin/sso", icon: Globe, label: "SSO" },
  { href: "/admin/security", icon: ShieldCheck, label: "Security" },
  { href: "/admin/users", icon: Users, label: "Users" },
  { href: "/admin/billing", icon: CreditCard, label: "Billing" },
  { href: "/admin/api", icon: Code2, label: "API Keys" },
  { href: "/admin/hipaa", icon: HeartPulse, label: "HIPAA" },
  { href: "/admin/hitrust", icon: Building2, label: "HITRUST" },
];

export function Sidebar() {
  const pathname = usePathname();
  const { sidebarOpen, toggleSidebar } = useAppStore();

  const isActive = (href: string) => {
    if (href === "/") return pathname === "/" || pathname === "";
    return pathname.startsWith(href);
  };

  return (
    <aside
      className={cn(
        "fixed left-0 top-0 z-40 flex h-screen flex-col border-r border-[var(--dgr-border)] bg-[var(--dgr-sidebar-bg)] transition-all duration-300",
        sidebarOpen ? "w-60" : "w-16"
      )}
    >
      <div className="flex h-16 items-center gap-3 border-b border-white/10 px-4">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent-500 font-bold text-white text-sm">
          DG
        </div>
        {sidebarOpen && (
          <span className="text-sm font-semibold text-[var(--dgr-sidebar-text)] whitespace-nowrap animate-fade-in">
            Deep Genome
          </span>
        )}
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-2 py-4 scrollbar-thin">
        {navItems.map((item) => {
          const active = isActive(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                active
                  ? "bg-[var(--dgr-sidebar-active)] text-white"
                  : "text-white/70 hover:bg-[var(--dgr-sidebar-hover)] hover:text-white"
              )}
              title={!sidebarOpen ? item.label : undefined}
            >
              <item.icon className="h-5 w-5 shrink-0" />
              {sidebarOpen && (
                <span className="animate-fade-in">{item.label}</span>
              )}
            </Link>
          );
        })}

        {/* Enterprise Section */}
        <div className="pt-4 mt-4 border-t border-white/10">
          {sidebarOpen && (
            <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-wider text-white/40 animate-fade-in">
              Enterprise
            </p>
          )}
          {enterpriseItems.map((item) => {
            const active = isActive(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                  active
                    ? "bg-[var(--dgr-sidebar-active)] text-white"
                    : "text-white/70 hover:bg-[var(--dgr-sidebar-hover)] hover:text-white"
                )}
                title={!sidebarOpen ? item.label : undefined}
              >
                <item.icon className="h-5 w-5 shrink-0" />
                {sidebarOpen && (
                  <span className="animate-fade-in">{item.label}</span>
                )}
              </Link>
            );
          })}
        </div>

        {/* Admin Section */}
        <div className="pt-4 mt-4 border-t border-white/10">
          {sidebarOpen && (
            <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-wider text-white/40 animate-fade-in">
              Admin
            </p>
          )}
          {adminItems.map((item) => {
            const active = isActive(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                  active
                    ? "bg-[var(--dgr-sidebar-active)] text-white"
                    : "text-white/70 hover:bg-[var(--dgr-sidebar-hover)] hover:text-white"
                )}
                title={!sidebarOpen ? item.label : undefined}
              >
                <item.icon className="h-5 w-5 shrink-0" />
                {sidebarOpen && (
                  <span className="animate-fade-in">{item.label}</span>
                )}
              </Link>
            );
          })}
        </div>
      </nav>

      <div className="border-t border-white/10 p-2">
        <button
          onClick={toggleSidebar}
          className="flex w-full items-center justify-center rounded-lg p-2.5 text-white/70 transition-colors hover:bg-[var(--dgr-sidebar-hover)] hover:text-white"
          aria-label={sidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
        >
          {sidebarOpen ? (
            <PanelLeftClose className="h-5 w-5" />
          ) : (
            <PanelLeftOpen className="h-5 w-5" />
          )}
        </button>
      </div>
    </aside>
  );
}
