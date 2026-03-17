/** A citation to a source referenced by an AI response. */
export interface Citation {
  id: string;
  source: string;
  title: string;
  authors: string[];
  year?: number;
  url?: string;
  relevanceScore: number;
}

/** Role of a message participant. */
export type ChatRole = "user" | "assistant" | "system";

/** Optional metadata attached to an assistant message. */
export interface ChatMessageMetadata {
  agentType?: string;
  toolsUsed?: string[];
  reasoningTrace?: string;
  confidenceScore?: number;
}

/** A single message in a conversation. */
export interface ChatMessage {
  id: string;
  conversationId: string;
  role: ChatRole;
  content: string;
  citations: Citation[];
  metadata: ChatMessageMetadata | null;
  createdAt: string;
}

/** A conversation thread within a project. */
export interface Conversation {
  id: string;
  projectId: string;
  title: string;
  messages: ChatMessage[];
  createdAt: string;
  updatedAt: string;
}

/** Request payload for sending a chat message. */
export interface ChatRequest {
  projectId: string;
  message: string;
  conversationId?: string;
}

/** Event type for streaming chat responses. */
export type ChatStreamEventType = "text" | "citation" | "tool_call" | "error" | "done";

/** A single server-sent event in a streaming chat response. */
export interface ChatStreamEvent {
  type: ChatStreamEventType;
  data: unknown;
}
