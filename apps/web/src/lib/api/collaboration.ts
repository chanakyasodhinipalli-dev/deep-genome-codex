import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "./client";

export interface Comment {
  id: string;
  targetType: string;
  targetId: string;
  userId: string;
  userName: string;
  userPicture: string | null;
  content: string;
  parentId: string | null;
  replyCount: number;
  createdAt: string;
  updatedAt: string;
}

export interface ActivityEntry {
  id: string;
  projectId: string;
  userId: string;
  userName: string;
  userPicture: string | null;
  action: string;
  resourceType: string;
  resourceId: string;
  resourceName: string;
  details: Record<string, unknown>;
  createdAt: string;
}

export interface SharedWorkspace {
  id: string;
  projectId: string;
  name: string;
  description: string;
  memberCount: number;
  members: {
    userId: string;
    userName: string;
    role: "owner" | "editor" | "viewer";
    joinedAt: string;
  }[];
  isPublic: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface ConfigVersion {
  id: string;
  projectId: string;
  analysisType: string;
  version: number;
  config: Record<string, unknown>;
  userId: string;
  userName: string;
  message: string;
  createdAt: string;
}

export function useComments(targetType: string, targetId: string) {
  return useQuery({
    queryKey: ["comments", targetType, targetId],
    queryFn: () =>
      apiClient.get<Comment[]>(
        `/api/v1/collaboration/comments?target_type=${targetType}&target_id=${targetId}`
      ),
    enabled: !!targetType && !!targetId,
  });
}

export function useCreateComment() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: {
      targetType: string;
      targetId: string;
      content: string;
      parentId?: string;
    }) => apiClient.post<Comment>("/api/v1/collaboration/comments", data),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["comments", variables.targetType, variables.targetId],
      });
    },
  });
}

export function useUpdateComment() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      commentId,
      content,
    }: {
      commentId: string;
      content: string;
      targetType: string;
      targetId: string;
    }) =>
      apiClient.put<Comment>(
        `/api/v1/collaboration/comments/${commentId}`,
        { content }
      ),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["comments", variables.targetType, variables.targetId],
      });
    },
  });
}

export function useDeleteComment() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      commentId,
    }: {
      commentId: string;
      targetType: string;
      targetId: string;
    }) =>
      apiClient.delete<void>(
        `/api/v1/collaboration/comments/${commentId}`
      ),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["comments", variables.targetType, variables.targetId],
      });
    },
  });
}

export function useActivityFeed(projectId: string) {
  return useQuery({
    queryKey: ["activity-feed", projectId],
    queryFn: () =>
      apiClient.get<ActivityEntry[]>(
        `/api/v1/collaboration/activity?project_id=${projectId}`
      ),
    enabled: !!projectId,
    refetchInterval: 30000,
  });
}

export function useWorkspaces(projectId: string) {
  return useQuery({
    queryKey: ["workspaces", projectId],
    queryFn: () =>
      apiClient.get<SharedWorkspace[]>(
        `/api/v1/collaboration/workspaces?project_id=${projectId}`
      ),
    enabled: !!projectId,
  });
}

export function useCreateWorkspace() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: {
      projectId: string;
      name: string;
      description: string;
      isPublic: boolean;
    }) =>
      apiClient.post<SharedWorkspace>(
        "/api/v1/collaboration/workspaces",
        data
      ),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["workspaces", variables.projectId],
      });
    },
  });
}

export function useConfigVersions(projectId: string, analysisType: string) {
  return useQuery({
    queryKey: ["config-versions", projectId, analysisType],
    queryFn: () =>
      apiClient.get<ConfigVersion[]>(
        `/api/v1/collaboration/configs?project_id=${projectId}&analysis_type=${analysisType}`
      ),
    enabled: !!projectId && !!analysisType,
  });
}
