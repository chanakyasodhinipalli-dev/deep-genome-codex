import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export interface Citation {
  id: string;
  title: string;
  source: string;
  url?: string;
  snippet: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  createdAt: string;
}

export interface Conversation {
  id: string;
  title: string;
  projectId?: string;
  messageCount: number;
  createdAt: string;
  updatedAt: string;
}

export interface SendMessageRequest {
  conversationId?: string;
  content: string;
  projectId?: string;
}

export interface SendMessageResponse {
  conversationId: string;
  message: ChatMessage;
}

export function useConversations(projectId?: string) {
  return useQuery({
    queryKey: ["conversations", { projectId }],
    queryFn: () => {
      const params = projectId ? `?projectId=${projectId}` : "";
      return apiClient.get<Conversation[]>(
        `/api/v1/chat/conversations${params}`
      );
    },
    staleTime: 30 * 1000,
  });
}

export function useConversation(id: string | null) {
  return useQuery({
    queryKey: ["conversation", id],
    queryFn: () =>
      apiClient.get<{ conversation: Conversation; messages: ChatMessage[] }>(
        `/api/v1/chat/conversations/${id}`
      ),
    enabled: !!id,
  });
}

export function useSendMessage() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (data: SendMessageRequest) => {
      const response = await apiClient.post<SendMessageResponse>(
        "/api/v1/chat/messages",
        data
      );
      return response;
    },
    onSuccess: (data) => {
      queryClient.invalidateQueries({
        queryKey: ["conversation", data.conversationId],
      });
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
    },
  });
}

export function useDeleteConversation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (id: string) => {
      await apiClient.delete(`/api/v1/chat/conversations/${id}`);
      return id;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
    },
  });
}
