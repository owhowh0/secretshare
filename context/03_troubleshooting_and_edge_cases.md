# Troubleshooting & Edge Cases

Start with the failing layer. UI and assets come from Next.js, secret and health routes go to FastAPI, and login goes to Keycloak. The local entry point is `http://localhost:3000`. [Routing table](01_architecture_and_routing.md#3-routes-and-health-probes)

## 1. Web and API respond while Keycloak fails

The preview readiness step polls the web page, `/api/health/ready`, and the Keycloak realm. The API's readiness response covers Redis and the application PostgreSQL connection. It can return `200` while Keycloak is still starting or its own database migrations have failed. On a timeout, the script prints the individual statuses, Compose state, and logs. [Readiness script](../.github/scripts/wait_services_ready.sh)

In the 8 December 2026 preview for PR #43, Web and API returned `200` while Keycloak timed out. The Keycloak log showed a Liquibase migration failing because PostgreSQL returned `No space left on device`. For that error, check the filesystem and inodes backing PostgreSQL's volume on the staging host (`df -h` and `df -i`). A fresh successful preview run is the evidence that login and the smoke suite work after the storage issue is resolved. [PR #43](https://github.com/owhowh0/secretshare/pull/43)

## 2. Login redirect or issuer mismatch

- **`Invalid parameter: redirect_uri`.** Compare the exact callback in the login URL with the browser client's registered callback. The current path is `/api/auth/callback/keycloak`. Check the scheme, hostname, and port. Keycloak imports the export for a new realm; editing the JSON alone leaves an existing realm's configuration in place. Preview and manual deployment have a callback sync helper for persistent databases. [Realm export](../keycloak/realm-export.json) · [Callback sync](../.github/scripts/sync_keycloak_redirect.sh)
- **NextAuth reports an issuer mismatch, or the API rejects an otherwise valid access token.** Compare the discovery document's `issuer`, the token's `iss` claim, and the configured public issuer. Check `KC_HOSTNAME` and the forwarded public scheme and port. HTTPS with an unexpected `:80` was a failure in the old ingress. The API accepts equivalent default-port forms such as HTTPS with or without `:443`. [Public URL wiring](02_authentication_and_keycloak.md#3-public-origin-and-internal-connection)
- **Direct token acquisition fails in smoke tests.** The browser client `secretshare-api` requires Authorization Code with PKCE. Use the test client `secretshare-test` and the provisioned test account for the automation. A new local stack needs the provisioning command after startup. [Realm and users](02_authentication_and_keycloak.md#2-realm-clients-and-demo-users)
- **Browser crypto is unavailable.** Open the app on HTTP loopback or a trusted HTTPS origin. A plain HTTP URL on another machine's LAN address can leave `window.crypto.subtle` unavailable. Preview HTTPS terminates at Tailscale Serve.

## 3. Preview cannot be reached

Check that the preview Tailscale sidecar joined the tailnet and Serve targets `http://web:3000`. The preview overlay removes the host port mapping on purpose. The deployment helper puts the preview hostname in the staging host's `/etc/hosts` once it learns the Tailscale node IP, allowing on-host probes before DNS propagation. Preview cleanup removes that entry. [Preview overlay](../docker-compose.preview.yml) · [Preview helper](../.github/scripts/docker_preview.sh) · [Serve configuration](../tailscale/serve.json)

## 4. Swagger is missing or blocked by CSP

The production API intentionally returns `404` for `/api/docs` and `/api/openapi.json`. Use the development overlay locally to inspect Swagger. In development, a blank Swagger page with blocked assets can mean the documentation-specific CSP was lost. The API only applies the relaxed policy to exact documentation paths. The Next.js app has its own nonce-based CSP, tested against the production web build. [API app factory](../api/app/main.py) · [API headers](../api/app/core/headers.py) · [Web CSP](../web/middleware.ts)

## 5. A database is missing or audit rows are absent

- **Keycloak database missing after reusing a volume.** The base stack creates the Keycloak database through the Postgres initialization script on a fresh data directory. Existing data directories skip the script. Check that the existing volume contains the database and that its name and user match `keycloak.conf`. PR #43 removed the separate one-off database initializer. [Postgres init script](../init-db/01-init-keycloak-db.sh) · [Keycloak configuration](../keycloak/keycloak.conf)
- **`relation "audit_events" does not exist`.** The API container upgrades to Alembic head before serving. Check the API startup log for a failed or skipped migration and verify the configured database. Audit records are written on a best-effort basis, so a write failure can leave a successful secret operation without an audit row. [Migration runner](../api/app/db/migrate.py) · [Audit service](../api/app/core/audit.py)

## 6. A secret cannot be created or revealed

| Symptom | What to check |
| --- | --- |
| `401` on reveal or key lookup | The browser has an access token, sends it as Bearer, and the token matches the configured audience and issuer. |
| `403` on reveal | The caller's Keycloak username (with `sub` as a fallback) must match the saved recipient. The denied request leaves the envelope and TTL intact. |
| `404` on reveal | The ID is unknown, the TTL expired, or the envelope was consumed. All three cases use the same reveal response. |
| Reveal succeeded, but the browser cannot decrypt | The current browser profile needs a matching private key in IndexedDB. Redis consumes the envelope before client-side decryption. |
| `413` or `422` during create | `413` comes from the total request-body limit. `422` comes from field validation, for example the ciphertext byte limit or TTL bounds. The validation handler omits rejected values. |
| `429` or several users share a quota | Check the route's rate-limit bucket and whether Next.js and the upstream proxy preserve the client IP. Missing forwarded IP information can make requests share the proxy's IP. Clients behind a shared external IP can also share a bucket. |
| `503` from a secret route | Check Redis availability and response time. The secret-store error includes a short `Retry-After`. |

For API errors, use the response's `X-Request-ID` to correlate with the API log. Keep it distinct from the secret ID when sharing diagnostics. [Error handlers](../api/app/api/errors.py) · [Secret lifecycle](06_secret_lifecycle_and_e2e_encryption.md) · [Client IP handling](01_architecture_and_routing.md#5-client-ip-behind-the-proxy)

## 7. Deployment completed before smoke tests ran

A previous preview passed before executing its smoke scripts because a command consumed the remainder of the script from the SSH process's stdin. The workflow sends remote code to `bash -s`. The shared scripts redirect stdin for commands that could read it, and the workflows verify completion markers for readiness and smoke verification. Check the logs for the verification job to confirm the tests reached their end. [Pipeline stages](04_ci_cd_and_deployment.md#2-pr-preview)

## 8. Earlier regressions

| Regression | What the current project does |
| --- | --- |
| A wrong recipient got `403` after the secret was deleted (PR #26) | Redis checks the recipient and deletes the envelope in one Lua operation. A real Redis test covers concurrent requests. |
| Tests still sent ciphertext-only bodies after the envelope contract changed | API tests can build current requests with `secret_body` and supply caller claims through the shared test helpers. |
| Access logs included a secret ID in the path | Reveal and existence checks accept the ID in JSON. Uvicorn also redacts old ID-bearing secret paths and omits query strings from access logs. |
| Older stacks used Traefik and early previews used URL subpaths | The current stack uses Next.js rewrites and separate HTTPS preview hostnames. |
| Deleting the base branch after merging a stacked PR closed its dependent PR | Retarget the dependent PR before deleting its base branch. |

[Tests and pull requests](07_working_conventions.md)
