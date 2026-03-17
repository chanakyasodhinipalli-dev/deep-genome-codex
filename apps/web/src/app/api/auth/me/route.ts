import { NextResponse } from "next/server";

export async function GET() {
  // Returns the current user from the Auth0 session.
  // In production, this reads the session cookie set by @auth0/nextjs-auth0.
  try {
    const { getSession } = await import("@auth0/nextjs-auth0");
    const session = await getSession();

    if (!session?.user) {
      return NextResponse.json(null, { status: 401 });
    }

    return NextResponse.json({
      id: session.user.sub,
      email: session.user.email,
      name: session.user.name,
      picture: session.user.picture,
      orgIds: session.user.org_ids || [],
    });
  } catch {
    return NextResponse.json(null, { status: 401 });
  }
}
