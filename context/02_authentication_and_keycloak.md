# Authentication & Keycloak

Keycloak signs users in and issues access tokens. NextAuth manages the web session. FastAPI verifies the access token on protected routes and uses the resulting identity to authorize reveal.

## 1. Browser sign-in

1. The browser starts sign-in through NextAuth at `/api/auth` and is redirected to Keycloak under `/keycloak`.
2. Keycloak returns an authorization code to the application's exact callback URL, `/api/auth/callback/keycloak` on the same public origin.
3. NextAuth exchanges the code for tokens. Authorization Code Flow with PKCE `S256` binds this exchange to the login that created it. The initial request carries a hash of a random verifier, and the token exchange supplies the verifier itself.
4. The NextAuth callback exposes the Keycloak access token and username to the client session. The browser uses `Authorization: Bearer <access_token>` when calling a protected API route.

[Auth.js configuration](../web/auth.ts) · [Realm export](../keycloak/realm-export.json) · [Frontend caller](../web/app/page.tsx)

## 2. Realm, clients, and demo users

The `secretshare` realm disables self-registration and uses an audience mapper on both clients so the API receives tokens intended for `secretshare-api`.

| Client | Purpose | Enabled flow |
| --- | --- | --- |
| `secretshare-api` | Interactive browser login | Authorization Code with required PKCE `S256` |
| `secretshare-test` | Automated OAuth and smoke tests | Direct Access Grants for generated test credentials |

The realm export contains client configuration and starts with an empty user list. After starting the local stack, `bash scripts/provision-keycloak-user.sh --no-otp` provisions `testuser` using the generated `TEST_USER_PASSWORD` from `.env`. CI uses the same single-user mode. The mock-user mode can provision `alice`, `bob`, and `carol` with generated passwords. The default account setup requires TOTP enrollment, while `--no-otp` prepares the test account for unattended sign-in. Keep generated credentials in local files. [Provisioning](../scripts/provision-keycloak-user.sh) · [Local walkthrough](../README.md#quick-start)

## 3. Public origin and internal connection

The public issuer contains the browser-facing origin and `/keycloak/realms/secretshare`. It is `http://localhost:3000/keycloak/realms/secretshare` by default and uses the preview's HTTPS hostname in a PR preview.

- Next.js proxies browser requests under `/keycloak` to the Keycloak container. NextAuth uses the public issuer for OIDC. Its server-side fetch can reach Keycloak over `INTERNAL_KEYCLOAK_URL` while forwarding the public host and scheme.
- FastAPI uses `KEYCLOAK_URL` to reach the JWKS endpoint. Its separate `KEYCLOAK_ISSUER` controls which `iss` claim it accepts.
- Keycloak reads the public URL in `KC_HOSTNAME` and the shared settings in `keycloak.conf`. The default Compose setups align the three services with the same public origin.

[NextAuth](../web/auth.ts) · [Base environment](../docker-compose.yml) · [Preview overrides](../docker-compose.preview.yml) · [Keycloak configuration](../keycloak/keycloak.conf)

### Callback URLs on existing databases

The browser client uses exact callback URLs. Preview deploys add the PR callback and web origin to the worktree's realm export before starting the stack. An existing realm may skip import. The preview and manual deploy helpers also sync the exact callback in the Keycloak database and remove the legacy bare wildcard redirect. [Preview realm helper](../scripts/add-keycloak-redirect.py) · [Callback sync](../.github/scripts/sync_keycloak_redirect.sh)

## 4. API token verification

`get_current_user` extracts the Bearer token and uses PyJWT to check its RS256 signature against Keycloak's public key selected by `kid`. The JWKS endpoint is under `<KEYCLOAK_URL>/realms/<KEYCLOAK_REALM>/protocol/openid-connect/certs`. It checks the audience, the expiration when present, and the issuer whenever `KEYCLOAK_ISSUER` is configured. Production requires an issuer. The allowed issuer list includes equivalent URLs with or without the scheme's default port. [Token verification](../api/app/core/auth.py) · [Settings](../api/app/core/config.py)

| Endpoint | Authorization |
| --- | --- |
| `GET /api/me` | Bearer token. Returns the verified claims. |
| `POST /api/keys/register` | Bearer token. Registers the key to the caller. |
| `GET /api/keys/{user_id}` | Bearer token. Any authenticated sender can look up a recipient's active public keys. |
| `POST /api/secrets/reveal` | Bearer token and matching recipient. |
| `POST /api/secrets`, `POST /api/secrets/exists`, `GET /api/health`, `GET /api/health/ready` | Public API routes. The web send flow still needs an authenticated key lookup. |

The API uses `preferred_username` with `sub` as a fallback for device registration and reveal. The sender normally addresses the secret to the recipient's username. A missing or invalid token gets `401` with `WWW-Authenticate: Bearer`. Rejected tokens receive a generic response. If the authenticated caller's identity differs from the stored recipient, reveal returns `403` and preserves the envelope. An unavailable JWKS endpoint can produce `503`. [API contract](../api/docs/architecture/api-contract.md) · [Secret lifecycle](06_secret_lifecycle_and_e2e_encryption.md)
