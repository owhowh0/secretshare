import type { NextConfig } from 'next'

// The Content-Security-Policy is deliberately not here: it carries a per-request
// nonce and is set in middleware.ts. Two CSP headers on one response would be
// intersected by the browser, so this table holds only the constant headers.
//
// HSTS is deliberately absent: it belongs to the TLS edge (R-12), and
// sending it over plain HTTP in development would poison the browser's HSTS
// cache for localhost.
const securityHeaders = [
  // Redundant with the CSP's frame-ancestors for current browsers, kept for
  // older ones: clickjacking a one-time reveal would burn the secret on the
  // attacker's behalf.
  { key: 'X-Frame-Options', value: 'DENY' },
  { key: 'X-Content-Type-Options', value: 'nosniff' },
  // A payload id in the URL must never leak to a third party (invariant 6).
  { key: 'Referrer-Policy', value: 'no-referrer' },
  { key: 'Permissions-Policy', value: 'geolocation=(), microphone=(), camera=()' },
  { key: 'Cross-Origin-Opener-Policy', value: 'same-origin' },
]

const nextConfig: NextConfig = {
  // Drops "X-Powered-By: Next.js" (ZAP alert 10037).
  poweredByHeader: false,
  basePath: process.env.NEXT_PUBLIC_BASE_PATH ?? '',
  trailingSlash: true,
  skipTrailingSlashRedirect: true,
  output: 'standalone',
  async rewrites() {
    const apiTarget = process.env.INTERNAL_API_URL || 'http://api:8000'
    const keycloakTarget = process.env.INTERNAL_KEYCLOAK_URL || 'http://keycloak:8080'
    return [
      {
        source: '/keycloak',
        destination: `${keycloakTarget}/keycloak`,
      },
      {
        source: '/keycloak/:path*',
        destination: `${keycloakTarget}/keycloak/:path*`,
      },
      {
        source: '/api/keys/:path*',
        destination: `${apiTarget}/keys/:path*`,
      },
      {
        source: '/api/secrets/:path*',
        destination: `${apiTarget}/secrets/:path*`,
      },
      {
        source: '/api/health/:path*',
        destination: `${apiTarget}/health/:path*`,
      },
      {
        source: '/api/me',
        destination: `${apiTarget}/me`,
      },
      {
        source: '/api/docs/:path*',
        destination: `${apiTarget}/docs/:path*`,
      },
      {
        source: '/api/openapi.json',
        destination: `${apiTarget}/openapi.json`,
      },
    ]
  },
  async headers() {
    return [
      {
        // Applied to app routes; /keycloak sets its own security & frame policies.
        source: '/((?!keycloak(?:/|$)).*)',
        headers: securityHeaders,
      },
    ]
  },
}

export default nextConfig
