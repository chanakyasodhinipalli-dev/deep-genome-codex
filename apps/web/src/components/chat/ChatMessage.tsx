"use client";

import { type ChatMessage as ChatMessageType } from "@/lib/api/chat";
import { cn, formatDate } from "@/lib/utils";

interface ChatMessageProps {
  message: ChatMessageType;
}

export function ChatMessage({ message }: ChatMessageProps) {
  const isUser = message.role === "user";

  return (
    <div
      className={cn(
        "flex animate-slide-up",
        isUser ? "justify-end" : "justify-start"
      )}
    >
      <div
        className={cn(
          "max-w-[85%] rounded-2xl px-4 py-2.5",
          isUser
            ? "bg-primary-700 text-white"
            : "bg-surface-100 text-[var(--dgr-text)] dark:bg-surface-800"
        )}
      >
        <div className="whitespace-pre-wrap text-sm leading-relaxed">
          {message.content}
        </div>

        {message.citations && message.citations.length > 0 && (
          <div className="mt-3 border-t border-surface-200 pt-2 dark:border-surface-700">
            <p className="mb-1.5 text-xs font-medium text-surface-500 dark:text-surface-400">
              Sources
            </p>
            <div className="space-y-1">
              {message.citations.map((citation, idx) => (
                <div key={citation.id} className="flex items-start gap-1.5">
                  <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-accent-100 text-[10px] font-bold text-accent-700 dark:bg-accent-900/30 dark:text-accent-400">
                    {idx + 1}
                  </span>
                  <div className="min-w-0">
                    {citation.url ? (
                      <a
                        href={citation.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-xs font-medium text-accent-600 hover:underline dark:text-accent-400"
                      >
                        {citation.title}
                      </a>
                    ) : (
                      <span className="text-xs font-medium text-surface-600 dark:text-surface-300">
                        {citation.title}
                      </span>
                    )}
                    <p className="text-xs text-surface-500 dark:text-surface-400">
                      {citation.source}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        <p
          className={cn(
            "mt-1 text-[10px]",
            isUser ? "text-white/50" : "text-surface-400"
          )}
        >
          {formatDate(message.createdAt)}
        </p>
      </div>
    </div>
  );
}
