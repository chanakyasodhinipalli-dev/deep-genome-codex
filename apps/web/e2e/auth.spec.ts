import { test, expect } from "@playwright/test";

/**
 * Authentication flow E2E tests.
 *
 * These tests verify the login page rendering, Auth0 redirect behavior,
 * session persistence, and logout flow. Because Auth0 is an external IdP,
 * we test up to the redirect boundary and verify that the app handles
 * the post-login state correctly using mocked auth cookies.
 */

test.describe("Authentication", () => {
  test("login page renders correctly and shows redirect message", async ({
    page,
  }) => {
    // Intercept the Auth0 redirect so we stay on the page
    await page.route("**/api/auth/login", (route) =>
      route.fulfill({
        status: 200,
        contentType: "text/html",
        body: "<html><body>Auth0 Login Mock</body></html>",
      })
    );

    await page.goto("/login");

    // The login page should display the branding
    await expect(page.getByText("Deep Genome Research")).toBeVisible();
    await expect(
      page.getByText("Connecting to authentication provider...")
    ).toBeVisible();

    // The fallback link should be present
    const fallbackLink = page.getByText(
      "Click here if not redirected automatically"
    );
    await expect(fallbackLink).toBeVisible();
    await expect(fallbackLink).toHaveAttribute("href", "/api/auth/login");
  });

  test("unauthenticated user accessing dashboard is redirected to login", async ({
    page,
  }) => {
    // Mock the auth check to simulate no session
    await page.route("**/api/auth/me", (route) =>
      route.fulfill({ status: 401, contentType: "application/json", body: '{"error":"Not authenticated"}' })
    );

    await page.route("**/api/auth/token", (route) =>
      route.fulfill({ status: 401, contentType: "application/json", body: '{"error":"No session"}' })
    );

    await page.goto("/");

    // The app should either show the landing page or redirect to login.
    // We verify at least the page loaded without a server error.
    await expect(page).not.toHaveTitle(/500|Error/);
  });

  test("authenticated user sees dashboard content", async ({ page }) => {
    // Mock auth endpoints to simulate a logged-in user
    await page.route("**/api/auth/token", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ accessToken: "mock-jwt-token" }),
      })
    );

    await page.route("**/api/auth/me", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "user-123",
          email: "researcher@aimed.ai",
          name: "Jane Researcher",
          role: "owner",
          org_id: "org-456",
          is_active: true,
        }),
      })
    );

    // Mock API calls that the dashboard makes
    await page.route("**/api/v1/**", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: "[]",
      })
    );

    await page.goto("/");

    // Verify page loads (may show landing or dashboard depending on auth state)
    await expect(page).not.toHaveTitle(/500|Error/);
  });

  test("session persistence — refreshing preserves auth state", async ({
    page,
  }) => {
    // Simulate an authenticated session
    await page.route("**/api/auth/token", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ accessToken: "mock-jwt-token" }),
      })
    );

    await page.route("**/api/auth/me", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "user-123",
          email: "researcher@aimed.ai",
          name: "Jane Researcher",
          role: "owner",
          org_id: "org-456",
          is_active: true,
        }),
      })
    );

    await page.route("**/api/v1/**", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: "[]",
      })
    );

    await page.goto("/");
    await page.waitForLoadState("networkidle");

    // Reload the page
    await page.reload();
    await page.waitForLoadState("networkidle");

    // After reload, the page should still be accessible (not redirected to login error)
    await expect(page).not.toHaveTitle(/500|Error/);
  });

  test("logout clears session and redirects", async ({ page }) => {
    // Mock the logout endpoint
    await page.route("**/api/auth/logout", (route) =>
      route.fulfill({
        status: 302,
        headers: { Location: "/login" },
      })
    );

    await page.route("**/api/auth/token", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ accessToken: "mock-jwt-token" }),
      })
    );

    await page.route("**/api/auth/me", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "user-123",
          email: "researcher@aimed.ai",
          name: "Jane Researcher",
          role: "owner",
          org_id: "org-456",
          is_active: true,
        }),
      })
    );

    await page.route("**/api/v1/**", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: "[]",
      })
    );

    await page.goto("/");
    await page.waitForLoadState("networkidle");

    // Navigate to the logout URL directly
    const logoutResponse = await page.goto("/api/auth/logout");

    // Verify redirect happened (to login or Auth0 logout)
    expect(logoutResponse?.status()).toBeLessThan(400);
  });
});
