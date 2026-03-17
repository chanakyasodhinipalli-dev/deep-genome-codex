import { NextResponse } from "next/server";

export async function GET() {
  // In production, this endpoint returns the Auth0 access token from the session.
  // The @auth0/nextjs-auth0 v4 SDK handles session management automatically
  // via the /api/auth/[auth0] catch-all route handler.
  //
  // This route extracts the access token from the Auth0 session cookie
  // so the client-side API client can include it in API requests.
  try {
    // Dynamic import to avoid build errors when Auth0 env vars are not set
    const { getAccessToken } = await import("@auth0/nextjs-auth0");
    const { accessToken } = await getAccessToken();
    return NextResponse.json({ accessToken });
  } catch {
    return NextResponse.json({ accessToken: null }, { status: 401 });
  }
}
