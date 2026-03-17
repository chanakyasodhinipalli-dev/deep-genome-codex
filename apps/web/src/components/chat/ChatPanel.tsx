"use client";

import { useState, useRef, useEffect } from "react";
import {
  MessageSquare,
  X,
  Send,
  Plus,
  Trash2,
  ChevronDown,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAppStore } from "@/lib/stores/app-store";
import { useChat } from "@/lib/hooks/useChat";
import { useConversations, useDeleteConversation } from "@/lib/api/chat";
import { ChatMessage } from "./ChatMessage";
import { Spinner } from "@/components/shared/LoadingScreen";

export function ChatPanel() {
  const { chatPanelOpen, toggleChatPanel, currentProjectId } = useAppStore();
  const {
    messages,
    isLoading,
    sendMessage,
    clearConversation,
    currentConversationId,
    setConversationId,
    loadMessages,
  } = useChat({
    projectId: currentProjectId || undefined,
  });

  const [inputValue, setInputValue] = useState("");
  const [showConversations, setShowConversations] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const { data: conversations } = useConversations(
    currentProjectId || undefined
  );
  const deleteConversation = useDeleteConversation();

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSend = async () => {
    const text = inputValue.trim();
    if (!text) return;
    setInputValue("");
    await sendMessage(text);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handleSelectConversation = (id: string) => {
    setConversationId(id);
    setShowConversations(false);
  };

  const handleNewConversation = () => {
    clearConversation();
    setShowConversations(false);
  };

  const handleDeleteConversation = (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    deleteConversation.mutate(id);
    if (currentConversationId === id) {
      clearConversation();
    }
  };

  if (!chatPanelOpen) {
    return (
      <button
        onClick={toggleChatPanel}
        className="fixed bottom-6 right-6 z-50 flex h-14 w-14 items-center justify-center rounded-full bg-accent-500 text-white shadow-lg transition-transform hover:scale-105 hover:bg-accent-600"
        aria-label="Open AI Chat"
      >
        <MessageSquare className="h-6 w-6" />
      </button>
    );
  }

  return (
    <div className="fixed right-0 top-0 z-50 flex h-screen w-full flex-col border-l border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] shadow-2xl sm:w-[30%] sm:min-w-[380px] sm:max-w-[500px] animate-slide-right">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-[var(--dgr-border)] px-4 py-3">
        <div className="flex items-center gap-2">
          <MessageSquare className="h-5 w-5 text-accent-500" />
          <h2 className="text-sm font-semibold text-[var(--dgr-text)]">
            AI Research Assistant
          </h2>
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={handleNewConversation}
            className="rounded-lg p-2 text-[var(--dgr-text-secondary)] transition-colors hover:bg-surface-100 dark:hover:bg-surface-800"
            title="New conversation"
          >
            <Plus className="h-4 w-4" />
          </button>
          <button
            onClick={toggleChatPanel}
            className="rounded-lg p-2 text-[var(--dgr-text-secondary)] transition-colors hover:bg-surface-100 dark:hover:bg-surface-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Conversation selector */}
      <div className="relative border-b border-[var(--dgr-border)] px-4 py-2">
        <button
          onClick={() => setShowConversations(!showConversations)}
          className="flex w-full items-center justify-between rounded-lg border border-[var(--dgr-border)] px-3 py-2 text-sm text-[var(--dgr-text)]"
        >
          <span className="truncate">
            {currentConversationId
              ? conversations?.find((c) => c.id === currentConversationId)
                  ?.title || "Current conversation"
              : "New conversation"}
          </span>
          <ChevronDown className="h-4 w-4 shrink-0 text-[var(--dgr-text-secondary)]" />
        </button>

        {showConversations && (
          <div className="absolute left-4 right-4 top-full z-10 mt-1 max-h-64 overflow-y-auto rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg-secondary)] shadow-lg scrollbar-thin">
            <button
              onClick={handleNewConversation}
              className="flex w-full items-center gap-2 px-3 py-2.5 text-sm text-accent-600 transition-colors hover:bg-surface-100 dark:hover:bg-surface-800"
            >
              <Plus className="h-4 w-4" />
              New conversation
            </button>
            {conversations?.map((conv) => (
              <button
                key={conv.id}
                onClick={() => handleSelectConversation(conv.id)}
                className={cn(
                  "flex w-full items-center justify-between px-3 py-2.5 text-left text-sm transition-colors hover:bg-surface-100 dark:hover:bg-surface-800",
                  conv.id === currentConversationId
                    ? "bg-primary-50 dark:bg-primary-900/20"
                    : ""
                )}
              >
                <span className="truncate text-[var(--dgr-text)]">
                  {conv.title}
                </span>
                <button
                  onClick={(e) => handleDeleteConversation(conv.id, e)}
                  className="shrink-0 rounded p-1 text-surface-400 transition-colors hover:text-red-500"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </button>
            ))}
            {(!conversations || conversations.length === 0) && (
              <p className="px-3 py-4 text-center text-xs text-[var(--dgr-text-secondary)]">
                No previous conversations
              </p>
            )}
          </div>
        )}
      </div>

      {/* Messages */}
      <div className="flex-1 space-y-4 overflow-y-auto px-4 py-4 scrollbar-thin">
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center py-12 text-center">
            <MessageSquare className="h-10 w-10 text-surface-300 dark:text-surface-600" />
            <p className="mt-3 text-sm font-medium text-[var(--dgr-text)]">
              How can I help with your research?
            </p>
            <p className="mt-1 text-xs text-[var(--dgr-text-secondary)]">
              Ask about sequences, structures, pathways, or literature.
            </p>
          </div>
        )}

        {messages.map((message) => (
          <ChatMessage key={message.id} message={message} />
        ))}

        {isLoading && messages[messages.length - 1]?.role !== "assistant" && (
          <div className="flex items-center gap-2 px-4 py-2">
            <Spinner />
            <span className="text-xs text-[var(--dgr-text-secondary)]">
              Thinking...
            </span>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <div className="border-t border-[var(--dgr-border)] px-4 py-3">
        <div className="flex items-end gap-2">
          <textarea
            ref={inputRef}
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask a question about your data..."
            rows={1}
            className="max-h-32 min-h-[40px] flex-1 resize-none rounded-lg border border-[var(--dgr-border)] bg-[var(--dgr-bg)] px-3 py-2.5 text-sm text-[var(--dgr-text)] placeholder:text-[var(--dgr-text-secondary)] focus:border-accent-500 focus:outline-none focus:ring-1 focus:ring-accent-500"
          />
          <button
            onClick={handleSend}
            disabled={!inputValue.trim() || isLoading}
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-accent-500 text-white transition-colors hover:bg-accent-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );
}
