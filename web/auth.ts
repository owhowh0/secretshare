import NextAuth, { customFetch } from "next-auth"
import Keycloak from "next-auth/providers/keycloak"

const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH ?? ""
const authBasePath = BASE_PATH ? `${BASE_PATH}/api/auth` : "/api/auth"
const rawIssuer =
  process.env.AUTH_KEYCLOAK_ISSUER ??
  process.env.KEYCLOAK_ISSUER ??
  `http://localhost${BASE_PATH}/keycloak/realms/secretshare`
const parsedIssuer = new URL(rawIssuer)
if (
  (parsedIssuer.protocol === "http:" && parsedIssuer.port === "80") ||
  (parsedIssuer.protocol === "https:" && parsedIssuer.port === "443")
) {
  parsedIssuer.port = ""
}
const keycloakIssuer = parsedIssuer.toString().replace(/\/+$/, "")
const internalKeycloakUrl = (process.env.INTERNAL_KEYCLOAK_URL ?? "").replace(/\/+$/, "")
const keycloakPath = process.env.KEYCLOAK_PATH ?? "/keycloak"
const externalBase = keycloakIssuer.includes(keycloakPath)
  ? keycloakIssuer.slice(0, keycloakIssuer.indexOf(keycloakPath))
  : ""

export const { handlers, signIn, signOut, auth } = NextAuth({
  basePath: authBasePath,
  trustHost: true,
  providers: [
    Keycloak({
      clientId:
        process.env.AUTH_KEYCLOAK_ID ??
        process.env.KEYCLOAK_CLIENT_ID ??
        "secretshare-api",
      clientSecret:
        process.env.AUTH_KEYCLOAK_SECRET ??
        process.env.KEYCLOAK_CLIENT_SECRET ??
        "",
      issuer: keycloakIssuer,
      async [customFetch](...args) {
        const [input, init] = args
        const url =
          typeof input === "string"
            ? input
            : input instanceof URL
              ? input.toString()
              : input.url
        if (internalKeycloakUrl && externalBase && url.startsWith(externalBase)) {
          const targetUrl = `${internalKeycloakUrl}${url.slice(externalBase.length)}`
          const ext = new URL(externalBase)
          const headers = new Headers(
            input instanceof Request ? input.headers : init?.headers,
          )
          headers.set("x-forwarded-host", ext.host)
          headers.set("x-forwarded-proto", ext.protocol.replace(":", ""))
          if (ext.port) headers.set("x-forwarded-port", ext.port)
          return fetch(targetUrl, { ...init, headers })
        }
        return fetch(...args)
      },
    }),
  ],
  callbacks: {
    async jwt({ token, account, profile }) {
      if (account) {
        token.accessToken = account.access_token
        token.idToken = account.id_token
      }
      if (profile) {
        token.username = (profile as any).preferred_username ?? (profile as any).sub
      }
      return token
    },
    async session({ session, token }) {
      if (token) {
        session.accessToken = token.accessToken as string
        if (token.username && session.user) {
          session.user.name = token.username as string
        }
      }
      return session
    },
  },
})
