import { NextRequest, NextResponse } from "next/server";

/**
 * Next.js Edge Middleware — adds security headers to every response.
 *
 * - Nonce-based CSP for inline scripts (required by Next.js).
 * - `unsafe-eval` is allowed in script-src because Monaco Editor needs it.
 * - All other directives follow strict defaults.
 */
export function middleware(request: NextRequest): NextResponse {
  const nonce = generateNonce();
  const cspDirectives = buildCSP(nonce);

  const response = NextResponse.next();

  // ── Content Security Policy ──────────────────────────────────────
  response.headers.set("Content-Security-Policy", cspDirectives);

  // ── Transport Security ───────────────────────────────────────────
  response.headers.set(
    "Strict-Transport-Security",
    "max-age=31536000; includeSubDomains; preload",
  );

  // ── Anti-MIME-sniffing ───────────────────────────────────────────
  response.headers.set("X-Content-Type-Options", "nosniff");

  // ── Clickjacking protection ──────────────────────────────────────
  response.headers.set("X-Frame-Options", "DENY");

  // ── XSS Protection header (disabled — CSP is the real control) ──
  response.headers.set("X-XSS-Protection", "0");

  // ── Referrer Policy ──────────────────────────────────────────────
  response.headers.set("Referrer-Policy", "strict-origin-when-cross-origin");

  // ── Permissions Policy ───────────────────────────────────────────
  response.headers.set(
    "Permissions-Policy",
    "camera=(), microphone=(), geolocation=(), interest-cohort=()",
  );

  // Pass the nonce to server components via a request header so that
  // Next.js <Script> tags can include it for inline scripts.
  response.headers.set("x-nonce", nonce);

  return response;
}

/**
 * Generate a base64-encoded 128-bit random nonce.
 *
 * The Edge runtime supports `crypto.getRandomValues` which is
 * cryptographically secure.
 */
function generateNonce(): string {
  const array = new Uint8Array(16);
  crypto.getRandomValues(array);
  // Convert to base64 using btoa (available in Edge runtime)
  let binary = "";
  for (let i = 0; i < array.length; i++) {
    binary += String.fromCharCode(array[i]);
  }
  return btoa(binary);
}

/**
 * Build the Content-Security-Policy header value.
 *
 * `'unsafe-eval'` is required for Monaco Editor's dynamic code evaluation.
 * The nonce allows Next.js to inject inline scripts safely.
 */
function buildCSP(nonce: string): string {
  const directives: Record<string, string> = {
    "default-src": "'self'",
    "script-src": `'self' 'nonce-${nonce}' 'unsafe-eval'`,
    "style-src": "'self' 'unsafe-inline'",
    "img-src": "'self' data: https:",
    "font-src": "'self' data:",
    "connect-src": "'self' https: wss:",
    "frame-ancestors": "'none'",
    "base-uri": "'self'",
    "form-action": "'self'",
    "object-src": "'none'",
    "upgrade-insecure-requests": "",
  };

  return Object.entries(directives)
    .map(([key, value]) => (value ? `${key} ${value}` : key))
    .join("; ");
}

/**
 * Match all routes except static assets and Next.js internals.
 */
export const config = {
  matcher: [
    /*
     * Match all request paths except:
     * - _next/static (static files)
     * - _next/image (image optimization files)
     * - favicon.ico (browser favicon)
     * - public folder assets
     */
    "/((?!_next/static|_next/image|favicon\\.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)",
  ],
};
