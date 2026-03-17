import { describe, it, expect, vi, beforeEach } from "vitest";

/**
 * Tests for the API client module (apps/web/src/lib/api/client.ts).
 *
 * These tests verify the apiClient helper functions: GET, POST, PUT, PATCH,
 * DELETE, and error handling behavior.
 */

// We need to mock fetch globally before importing the module
const mockFetch = vi.fn();
globalThis.fetch = mockFetch;

// Mock crypto.randomUUID
if (!globalThis.crypto?.randomUUID) {
  Object.defineProperty(globalThis, "crypto", {
    value: { randomUUID: () => "test-uuid-1234" },
    writable: true,
  });
}

// Import the module under test
const { apiClient, ApiClientError } = await import("@/lib/api/client");

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function mockFetchResponse(
  body: unknown,
  status = 200,
  statusText = "OK"
): void {
  mockFetch.mockResolvedValueOnce({
    ok: status >= 200 && status < 300,
    status,
    statusText,
    json: () => Promise.resolve(body),
    text: () => Promise.resolve(JSON.stringify(body)),
    headers: new Headers({ "content-type": "application/json" }),
  });
}

function mockAuthTokenResponse(): void {
  // Mock the /api/auth/token call that getAuthHeaders makes
  mockFetch.mockResolvedValueOnce({
    ok: true,
    status: 200,
    json: () => Promise.resolve({ accessToken: "test-token-abc" }),
  });
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("apiClient", () => {
  beforeEach(() => {
    mockFetch.mockReset();
  });

  describe("GET requests", () => {
    it("sends a GET request with auth headers", async () => {
      mockAuthTokenResponse();
      mockFetchResponse({ data: "hello" });

      const result = await apiClient.get<{ data: string }>("/api/v1/test");

      expect(result).toEqual({ data: "hello" });
      // First call: auth token fetch, second call: actual API request
      expect(mockFetch).toHaveBeenCalledTimes(2);

      const [url, options] = mockFetch.mock.calls[1];
      expect(url).toContain("/api/v1/test");
      expect(options.method).toBe("GET");
      expect(options.headers["Authorization"]).toBe("Bearer test-token-abc");
      expect(options.headers["Content-Type"]).toBe("application/json");
      expect(options.headers["X-Request-ID"]).toBeTruthy();
    });

    it("works without auth token", async () => {
      // Auth token call fails
      mockFetch.mockResolvedValueOnce({
        ok: false,
        status: 401,
        json: () => Promise.resolve({ error: "No session" }),
      });
      mockFetchResponse({ items: [] });

      const result = await apiClient.get<{ items: unknown[] }>("/api/v1/items");
      expect(result).toEqual({ items: [] });
    });
  });

  describe("POST requests", () => {
    it("sends JSON body in POST request", async () => {
      mockAuthTokenResponse();
      mockFetchResponse({ id: "new-123" }, 201, "Created");

      const result = await apiClient.post<{ id: string }>("/api/v1/items", {
        name: "test",
      });

      expect(result).toEqual({ id: "new-123" });

      const [, options] = mockFetch.mock.calls[1];
      expect(options.method).toBe("POST");
      expect(options.body).toBe(JSON.stringify({ name: "test" }));
    });

    it("sends POST without body", async () => {
      mockAuthTokenResponse();
      mockFetchResponse({ status: "ok" });

      await apiClient.post("/api/v1/trigger");

      const [, options] = mockFetch.mock.calls[1];
      expect(options.method).toBe("POST");
      expect(options.body).toBeUndefined();
    });
  });

  describe("PUT requests", () => {
    it("sends PUT request with body", async () => {
      mockAuthTokenResponse();
      mockFetchResponse({ updated: true });

      const result = await apiClient.put<{ updated: boolean }>(
        "/api/v1/items/123",
        { name: "updated" }
      );

      expect(result).toEqual({ updated: true });

      const [, options] = mockFetch.mock.calls[1];
      expect(options.method).toBe("PUT");
    });
  });

  describe("PATCH requests", () => {
    it("sends PATCH request with partial body", async () => {
      mockAuthTokenResponse();
      mockFetchResponse({ name: "patched" });

      const result = await apiClient.patch<{ name: string }>(
        "/api/v1/items/123",
        { name: "patched" }
      );

      expect(result).toEqual({ name: "patched" });

      const [, options] = mockFetch.mock.calls[1];
      expect(options.method).toBe("PATCH");
    });
  });

  describe("DELETE requests", () => {
    it("sends DELETE request", async () => {
      mockAuthTokenResponse();
      // 204 No Content
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 204,
        statusText: "No Content",
        json: () => Promise.reject(new Error("No body")),
      });

      const result = await apiClient.delete("/api/v1/items/123");

      expect(result).toBeUndefined();

      const [, options] = mockFetch.mock.calls[1];
      expect(options.method).toBe("DELETE");
    });
  });

  describe("Error handling", () => {
    it("throws ApiClientError on 4xx response", async () => {
      mockAuthTokenResponse();
      mockFetch.mockResolvedValueOnce({
        ok: false,
        status: 404,
        statusText: "Not Found",
        json: () => Promise.resolve({ detail: "Item not found" }),
      });

      await expect(apiClient.get("/api/v1/items/999")).rejects.toThrow(
        ApiClientError
      );

      try {
        mockAuthTokenResponse();
        mockFetch.mockResolvedValueOnce({
          ok: false,
          status: 404,
          statusText: "Not Found",
          json: () => Promise.resolve({ detail: "Item not found" }),
        });
        await apiClient.get("/api/v1/items/999");
      } catch (error) {
        expect(error).toBeInstanceOf(ApiClientError);
        const apiError = error as InstanceType<typeof ApiClientError>;
        expect(apiError.status).toBe(404);
        expect(apiError.message).toContain("404");
        expect(apiError.detail).toEqual({ detail: "Item not found" });
      }
    });

    it("throws ApiClientError on 5xx response", async () => {
      mockAuthTokenResponse();
      mockFetch.mockResolvedValueOnce({
        ok: false,
        status: 500,
        statusText: "Internal Server Error",
        json: () =>
          Promise.reject(new Error("not json")),
        text: () => Promise.resolve("Internal Server Error"),
      });

      await expect(apiClient.get("/api/v1/broken")).rejects.toThrow(
        ApiClientError
      );
    });

    it("handles non-JSON error response body", async () => {
      mockAuthTokenResponse();
      mockFetch.mockResolvedValueOnce({
        ok: false,
        status: 502,
        statusText: "Bad Gateway",
        json: () => Promise.reject(new Error("not json")),
        text: () => Promise.resolve("<html>Bad Gateway</html>"),
      });

      try {
        await apiClient.get("/api/v1/proxy-error");
      } catch (error) {
        const apiError = error as InstanceType<typeof ApiClientError>;
        expect(apiError.status).toBe(502);
        expect(apiError.detail).toBe("<html>Bad Gateway</html>");
      }
    });
  });

  describe("AbortSignal support", () => {
    it("passes abort signal to fetch", async () => {
      const controller = new AbortController();
      mockAuthTokenResponse();
      mockFetchResponse({ data: "ok" });

      await apiClient.get("/api/v1/test", { signal: controller.signal });

      const [, options] = mockFetch.mock.calls[1];
      expect(options.signal).toBe(controller.signal);
    });
  });
});
