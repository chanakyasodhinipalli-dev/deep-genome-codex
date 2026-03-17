const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface ApiError {
  status: number;
  message: string;
  detail?: unknown;
}

class ApiClientError extends Error {
  status: number;
  detail?: unknown;

  constructor({ status, message, detail }: ApiError) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.detail = detail;
  }
}

async function getAuthHeaders(): Promise<Record<string, string>> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    "X-Request-ID": crypto.randomUUID(),
  };

  try {
    const res = await fetch("/api/auth/token", { credentials: "same-origin" });
    if (res.ok) {
      const data = await res.json();
      if (data.accessToken) {
        headers["Authorization"] = `Bearer ${data.accessToken}`;
      }
    }
  } catch {
    // Running server-side or auth not available; continue without token
  }

  return headers;
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  options?: { signal?: AbortSignal; headers?: Record<string, string> }
): Promise<T> {
  const url = `${BASE_URL}${path}`;
  const headers = await getAuthHeaders();

  if (options?.headers) {
    Object.assign(headers, options.headers);
  }

  const res = await fetch(url, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
    signal: options?.signal,
  });

  if (!res.ok) {
    let detail: unknown;
    try {
      detail = await res.json();
    } catch {
      detail = await res.text();
    }
    throw new ApiClientError({
      status: res.status,
      message: `API request failed: ${res.status} ${res.statusText}`,
      detail,
    });
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return res.json() as Promise<T>;
}

function streamRequest(
  path: string,
  body: unknown,
  options?: { signal?: AbortSignal }
): {
  getReader: () => Promise<ReadableStreamDefaultReader<string>>;
} {
  return {
    async getReader() {
      const url = `${BASE_URL}${path}`;
      const headers = await getAuthHeaders();
      headers["Accept"] = "text/event-stream";

      const res = await fetch(url, {
        method: "POST",
        headers,
        body: JSON.stringify(body),
        signal: options?.signal,
      });

      if (!res.ok) {
        throw new ApiClientError({
          status: res.status,
          message: `Stream request failed: ${res.status}`,
        });
      }

      const reader = res.body
        ?.pipeThrough(new TextDecoderStream())
        .getReader();

      if (!reader) {
        throw new Error("Response body is null");
      }

      return reader;
    },
  };
}

export const apiClient = {
  get: <T>(path: string, options?: { signal?: AbortSignal }) =>
    request<T>("GET", path, undefined, options),
  post: <T>(path: string, body?: unknown, options?: { signal?: AbortSignal }) =>
    request<T>("POST", path, body, options),
  put: <T>(path: string, body?: unknown, options?: { signal?: AbortSignal }) =>
    request<T>("PUT", path, body, options),
  patch: <T>(
    path: string,
    body?: unknown,
    options?: { signal?: AbortSignal }
  ) => request<T>("PATCH", path, body, options),
  delete: <T>(path: string, options?: { signal?: AbortSignal }) =>
    request<T>("DELETE", path, undefined, options),
  stream: streamRequest,
};

export { ApiClientError };
