import { useState, useCallback, useRef } from "react";
import { type ChatMessage, type Citation } from "@/lib/api/chat";
import { generateId } from "@/lib/utils";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface UseChatOptions {
  projectId?: string;
}

interface UseChatReturn {
  messages: ChatMessage[];
  isLoading: boolean;
  currentConversationId: string | null;
  sendMessage: (content: string) => Promise<void>;
  clearConversation: () => void;
  setConversationId: (id: string | null) => void;
  loadMessages: (messages: ChatMessage[]) => void;
}

export function useChat(options?: UseChatOptions): UseChatReturn {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [currentConversationId, setCurrentConversationId] = useState<
    string | null
  >(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const sendMessage = useCallback(
    async (content: string) => {
      if (!content.trim() || isLoading) return;

      const userMessage: ChatMessage = {
        id: generateId(),
        role: "user",
        content,
        createdAt: new Date().toISOString(),
      };

      setMessages((prev) => [...prev, userMessage]);
      setIsLoading(true);

      abortControllerRef.current?.abort();
      const controller = new AbortController();
      abortControllerRef.current = controller;

      const assistantMessageId = generateId();

      try {
        const tokenRes = await fetch("/api/auth/token", {
          credentials: "same-origin",
        });
        const headers: Record<string, string> = {
          "Content-Type": "application/json",
          Accept: "text/event-stream",
          "X-Request-ID": generateId(),
        };

        if (tokenRes.ok) {
          const tokenData = await tokenRes.json();
          if (tokenData.accessToken) {
            headers["Authorization"] = `Bearer ${tokenData.accessToken}`;
          }
        }

        const res = await fetch(`${BASE_URL}/api/v1/chat/messages/stream`, {
          method: "POST",
          headers,
          body: JSON.stringify({
            conversationId: currentConversationId,
            content,
            projectId: options?.projectId,
          }),
          signal: controller.signal,
        });

        if (!res.ok) {
          throw new Error(`Chat request failed: ${res.status}`);
        }

        const reader = res.body
          ?.pipeThrough(new TextDecoderStream())
          .getReader();

        if (!reader) {
          throw new Error("No response body");
        }

        let assistantContent = "";
        let citations: Citation[] = [];
        let receivedConversationId = currentConversationId;

        const assistantMessage: ChatMessage = {
          id: assistantMessageId,
          role: "assistant",
          content: "",
          createdAt: new Date().toISOString(),
        };

        setMessages((prev) => [...prev, assistantMessage]);

        let buffer = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += value;
          const lines = buffer.split("\n");
          buffer = lines.pop() || "";

          for (const line of lines) {
            if (!line.startsWith("data: ")) continue;
            const data = line.slice(6);

            if (data === "[DONE]") continue;

            try {
              const parsed = JSON.parse(data);

              if (parsed.conversationId) {
                receivedConversationId = parsed.conversationId;
              }

              if (parsed.type === "content" && parsed.content) {
                assistantContent += parsed.content;
                setMessages((prev) =>
                  prev.map((m) =>
                    m.id === assistantMessageId
                      ? { ...m, content: assistantContent }
                      : m
                  )
                );
              }

              if (parsed.type === "citations" && parsed.citations) {
                citations = parsed.citations;
                setMessages((prev) =>
                  prev.map((m) =>
                    m.id === assistantMessageId ? { ...m, citations } : m
                  )
                );
              }
            } catch {
              // Ignore non-JSON SSE lines
            }
          }
        }

        if (receivedConversationId) {
          setCurrentConversationId(receivedConversationId);
        }
      } catch (error) {
        if ((error as Error).name === "AbortError") return;

        const errorMessage: ChatMessage = {
          id: assistantMessageId,
          role: "assistant",
          content:
            "I encountered an error processing your request. Please try again.",
          createdAt: new Date().toISOString(),
        };

        setMessages((prev) => {
          const existing = prev.find((m) => m.id === assistantMessageId);
          if (existing) {
            return prev.map((m) =>
              m.id === assistantMessageId ? errorMessage : m
            );
          }
          return [...prev, errorMessage];
        });
      } finally {
        setIsLoading(false);
      }
    },
    [isLoading, currentConversationId, options?.projectId]
  );

  const clearConversation = useCallback(() => {
    abortControllerRef.current?.abort();
    setMessages([]);
    setCurrentConversationId(null);
    setIsLoading(false);
  }, []);

  const loadMessages = useCallback((msgs: ChatMessage[]) => {
    setMessages(msgs);
  }, []);

  const setConversationId = useCallback((id: string | null) => {
    setCurrentConversationId(id);
  }, []);

  return {
    messages,
    isLoading,
    currentConversationId,
    sendMessage,
    clearConversation,
    setConversationId,
    loadMessages,
  };
}
