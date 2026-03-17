"use client";

import { useEffect, memo } from "react";
import { useRouter } from "next/navigation";
import { Sidebar } from "@/components/layout/Sidebar";
import { TopBar } from "@/components/layout/TopBar";
import { ChatPanel } from "@/components/chat/ChatPanel";
import { CommandPalette } from "@/components/shared/CommandPalette";
import { KeyboardShortcuts } from "@/components/shared/KeyboardShortcuts";
import { useAppStore } from "@/lib/stores/app-store";
import { useUser } from "@/lib/api/auth";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { cn } from "@/lib/utils";

const MemoizedSidebar = memo(Sidebar);
const MemoizedTopBar = memo(TopBar);

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const router = useRouter();
  const { data: user, isLoading } = useUser();
  const { sidebarOpen, chatPanelOpen } = useAppStore();

  useEffect(() => {
    if (!isLoading && !user) {
      router.replace("/");
    }
  }, [user, isLoading, router]);

  if (isLoading) {
    return <LoadingScreen message="Loading your workspace..." />;
  }

  if (!user) {
    return <LoadingScreen message="Redirecting..." />;
  }

  return (
    <div className="flex min-h-screen">
      <MemoizedSidebar />

      <div
        className={cn(
          "flex flex-1 flex-col transition-all duration-300",
          sidebarOpen ? "ml-60" : "ml-16"
        )}
      >
        <MemoizedTopBar />
        <main
          className={cn(
            "flex-1 p-6 transition-all duration-300",
            chatPanelOpen && "mr-[30%] min-[380px]:mr-[380px]"
          )}
        >
          {children}
        </main>
      </div>

      <ChatPanel />
      <CommandPalette />
      <KeyboardShortcuts />
    </div>
  );
}
