/** Structured API error returned by all endpoints. */
export interface ApiError {
  code: string;
  message: string;
  details: Record<string, unknown> | null;
}

/** Standard envelope for all API responses. */
export interface ApiResponse<T> {
  success: boolean;
  data: T;
  error: ApiError | null;
  requestId: string;
}

/** Paginated list response. */
export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
  hasMore: boolean;
}

/** Health check response for a service. */
export interface HealthStatus {
  service: string;
  status: "healthy" | "degraded" | "unhealthy";
  version: string;
  /** Uptime in seconds. */
  uptime: number;
  /** Individual subsystem health checks. */
  checks: Record<string, boolean>;
}
