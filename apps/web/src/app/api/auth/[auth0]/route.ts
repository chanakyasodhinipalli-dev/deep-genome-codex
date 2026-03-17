// Auth0 catch-all route handler for login, logout, and callback.
// This handles:
//   GET /api/auth/login    -> Redirects to Auth0 Universal Login
//   GET /api/auth/logout   -> Clears session and redirects to Auth0 logout
//   GET /api/auth/callback -> Handles the Auth0 callback after login
//   GET /api/auth/me       -> Returns the user profile from the session

export async function GET(
  request: Request,
  { params }: { params: Promise<{ auth0: string }> }
) {
  try {
    const { handleAuth } = await import("@auth0/nextjs-auth0");
    const handler = handleAuth();
    // handleAuth returns a function that handles GET requests
    const { auth0 } = await params;
    const url = new URL(request.url);
    url.pathname = `/api/auth/${auth0}`;
    const modifiedRequest = new Request(url.toString(), request);
    return handler(modifiedRequest);
  } catch (error) {
    // If Auth0 is not configured, return a helpful error
    return new Response(
      JSON.stringify({
        error: "Auth0 is not configured",
        message:
          "Set AUTH0_SECRET, AUTH0_BASE_URL, AUTH0_ISSUER_BASE_URL, and AUTH0_CLIENT_ID environment variables.",
      }),
      {
        status: 500,
        headers: { "Content-Type": "application/json" },
      }
    );
  }
}
