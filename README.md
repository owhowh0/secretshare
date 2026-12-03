# SecretShare

SecretShare is a secure, ephemeral secret-sharing platform featuring **client-side end-to-end hybrid encryption** (Web Crypto API: RSA-OAEP 2048 + AES-GCM-256), zero-trust authentication via **Keycloak** (OAuth2 / OIDC with PKCE), **Next.js** frontend with NextAuth, **FastAPI** backend, ephemeral storage with **Redis**, audit logging in **PostgreSQL**, internal **TLS encryption** across datastores, and unified edge routing with **Traefik**.

---

## Table of Contents
- [Key Features](#key-features)
- [Architecture & Ingress Routing](#architecture--ingress-routing)
- [Quick Start](#quick-start)
- [Testing Credentials](#testing-credentials)
- [Environment Variables](#environment-variables)
- [End-to-End Hybrid Encryption](#end-to-end-hybrid-encryption)
- [Design Decisions and Trade-offs](#design-decisions-and-trade-offs)
- [Known Limitations](#known-limitations)
- [Security Improvements](#security-improvements)
- [Running Automated Tests](#running-automated-tests)
- [CI/CD & Deployment Workflows](#cicd--deployment-workflows)

---

## Key Features

- **Zero-Knowledge Architecture**: Secrets are encrypted in the browser before transmission using the Web Crypto API. The server only stores opaque ciphertext.
- **One-Time Burn & Ephemeral TTL**: Secrets are automatically deleted upon first retrieval (burn-on-read) or when their configurable TTL expires.
- **Client-Side Hybrid Encryption**: Recipients publish device public keys. Senders encrypt a random AES-GCM-256 key with the recipient's public key; only the recipient's private key can decrypt the secret.
- **Shareable Links & Burn Warning**: Creating a secret produces a direct shareable link (`/?id=<payload_id>`). Opening the link automatically verifies existence and prompts a burn-after-reading warning notice before one-time retrieval.
- **Internal Datastore TLS**: Both PostgreSQL and Redis communicate over TLS using certificates provisioned at boot by an automated `tls-init` service.
- **OIDC / OAuth2 with PKCE**: Integrated Keycloak realm pre-provisioned for browser and API authentication.
- **Edge Path-Based Routing**: Traefik handles all ingress routing on a single port without complex host subdomain configurations.

---

## Architecture & Ingress Routing

All incoming traffic enters via **Traefik**, which routes requests cleanly by path prefix:

| Component | Local URL | PR Preview URL (Ephemeral) | Description |
| :--- | :--- | :--- | :--- |
| **Web Frontend** | `http://localhost/` | `https://pr-<N>.<domain>/` | Next.js (React) application with NextAuth |
| **API & Swagger Docs** | `http://localhost/api/docs` | `https://pr-<N>.<domain>/api/docs` | FastAPI backend with OpenAPI 3.0 documentation |
| **API Liveness** | `http://localhost/api/health` | `https://pr-<N>.<domain>/api/health` | Checks that the API process responds |
| **API Readiness** | `http://localhost/api/health/ready` | `https://pr-<N>.<domain>/api/health/ready` | Checks that Redis and PostgreSQL respond |
| **Keycloak Realm** | `http://localhost/keycloak` | `https://pr-<N>.<domain>/keycloak` | Identity & Access Management (OIDC / OAuth2) |
| **Traefik Dashboard** | `http://127.0.0.1:8080/` | *Disabled* | Ingress and router observability (localhost only) |

### Internal Datastore Topology
```
                     ┌──────────────────────────────────────────────┐
                     │          Docker Network: traefik-net         │
                     │                                              │
  Public Traffic ──► │  Traefik (:80) ──┬──► Next.js Web (:3000)    │
                     │                  ├──► Keycloak (:8080)       │
                     │                  └──► FastAPI (:8000)        │
                     └──────────────────────────────┬───────────────┘
                                                    │
                     ┌──────────────────────────────▼───────────────┐
                     │          Docker Network: default             │
                     │                                              │
                     │  FastAPI (:8000)                             │
                     │    ├── (TLS via CA) ──► PostgreSQL (:5432)   │
                     │    └── (TLS via CA) ──► Redis (:6379)        │
                     │                                              │
                     │  tls-init: Provisions self-signed CA & certs │
                     └──────────────────────────────────────────────┘
```

---

## Quick Start

Use Docker with Compose v2 and a shell with `sh` and OpenSSL. The default `docker-compose.yml` includes Traefik and serves the app at `http://localhost/`.

```bash
git clone https://github.com/owhowh0/secretshare.git
cd secretshare

# Run once to generate .env and random service credentials.
sh scripts/init-env.sh

docker network inspect traefik-net >/dev/null 2>&1 || docker network create traefik-net
docker compose up -d --build --wait

curl -fsS http://localhost/api/health/ready

# Provision the local demo user using TEST_USER_PASSWORD from .env (skips TOTP prompt)
bash scripts/provision-keycloak-user.sh --no-otp
```

Open `http://localhost/` and sign in as `testuser` using `TEST_USER_PASSWORD` from `.env` (or provision interactive 2FA users via `bash scripts/provision-keycloak-user.sh`). Send a test secret to `testuser`, open its link in the signed-in browser, and reveal it. Opening the link again should show that the secret is unavailable. Use `docker compose down` when finished.

### Development and Deployment

The base stack runs the API with `ENVIRONMENT=production` and Keycloak with `start`. The development override uses `ENVIRONMENT=development` and `start-dev`. After generating `.env` and creating the shared network, start the development stack with this command.

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build --wait
```

Compose requires `AUTH_SECRET`, `POSTGRES_PASSWORD`, and `KEYCLOAK_ADMIN_PASSWORD` in both stacks. The pull-request workflow deploys `docker-compose.preview.yml` with shared Traefik ingress and Tailscale HTTPS.

---

## Testing Credentials

[`keycloak/realm-export.json`](keycloak/realm-export.json) configures the `secretshare` realm with brute-force protection, explicit redirect URIs, `directAccessGrantsEnabled: false` on the browser PKCE client (`secretshare-api`), and TOTP 2FA (`CONFIGURE_TOTP`) enabled by default for new interactive users. No hard-coded end-user password is stored in the realm export.

### End-User Account (Browser & API Testing)
Provision users with generated or `.env` credentials after the stack starts (or create one in the Keycloak Admin Console, which prompts for TOTP 2FA setup on first browser login):
```bash
# Single user with TOTP 2FA required on first browser login:
bash scripts/provision-keycloak-user.sh alice '<password>' alice@example.com

# Interactive 3-user setup (alice, bob, carol) with generated passwords:
bash scripts/provision-keycloak-user.sh

# Automated demo / CI user (uses TEST_USER_PASSWORD from .env, skips OTP prompt):
bash scripts/provision-keycloak-user.sh --no-otp
```
- **Realm**: `secretshare`
- **Browser Client ID**: `secretshare-api` (Authorization Code + PKCE, `directAccessGrantsEnabled: false`)
- **Automated Test Client ID**: `secretshare-test` (direct grant for CI scripts; maps `secretshare-api` audience)

### Keycloak Administrator Account
- **Username**: `admin`
- **Password**: the value of `KEYCLOAK_ADMIN_PASSWORD` in your `.env` (no default)
- **Console URL**: `http://localhost/keycloak`

### Database (PostgreSQL)
- **User**: `secretshare`
- **Password**: the value of `POSTGRES_PASSWORD` in your `.env` (no default)
- **Databases**:
  - Main App DB: `secretshare`
  - Keycloak DB: `keycloak`

---

## Environment Variables

| Variable | Default | Scope | Description |
| :--- | :--- | :--- | :--- |
| `POSTGRES_USER` | `secretshare` | DB / App | PostgreSQL username |
| `POSTGRES_PASSWORD` | **required** | DB / App | PostgreSQL password |
| `POSTGRES_DB` | `secretshare` | App | Application database name |
| `POSTGRES_PORT` | `5432` | DB | Host port binding for PostgreSQL |
| `DB_HOST` | `db` | App / KC | Hostname of the PostgreSQL service |
| `REDIS_HOST` | `redis` | App | Hostname of the Redis service |
| `REDIS_PORT` | `6379` | App | Port of the Redis service |
| `REDIS_URL` | `rediss://redis:6379/0` | App | Redis connection URI. Compose Redis is TLS-only, so it must be `rediss://`; leave unset to use the default |
| `TLS_CA_CERT` | `/certs/ca.crt` | App | Path to trusted CA certificate for internal TLS |
| `KEYCLOAK_ADMIN` | `admin` | Keycloak | Keycloak administrator username |
| `KEYCLOAK_ADMIN_PASSWORD`| **required** | Keycloak | Keycloak administrator password |
| `KEYCLOAK_DB` | `keycloak` | Keycloak | Dedicated Keycloak database name |
| `KEYCLOAK_REALM` | `secretshare` | Shared | Active Keycloak realm |
| `KEYCLOAK_CLIENT_ID` | `secretshare-api` | Shared | Public OIDC client ID |
| `KEYCLOAK_URL` | `http://keycloak:8080/keycloak` | App / Web | Keycloak OIDC issuer URL |
| `KEYCLOAK_PATH` | `/keycloak` | Traefik | Ingress path prefix for Keycloak |
| `AUTH_SECRET` | **required** | NextAuth | Secret (≥ 32 characters) for NextAuth session encryption, e.g. `openssl rand -hex 32` |
| `ENVIRONMENT` | set by compose file | FastAPI | `production` in `docker-compose.yml`, `development` with `docker-compose.dev.yml`; production fails fast on missing settings |
| `LOG_LEVEL` | `INFO` | FastAPI / Uvicorn | Minimum severity for application, server, and access logs |
| `API_ROOT_PATH` | `/api` | FastAPI | Ingress path prefix for FastAPI |
| `REDIS_CONNECT_TIMEOUT_SECONDS` / `REDIS_SOCKET_TIMEOUT_SECONDS` | `3` / `5` | FastAPI | Redis connect / per-command timeout; a hung Redis yields `503` instead of a hanging request |
| `DB_CONNECT_TIMEOUT_SECONDS` / `DB_COMMAND_TIMEOUT_SECONDS` / `DB_POOL_TIMEOUT_SECONDS` | `5` / `10` / `10` | FastAPI | PostgreSQL connect / per-query / wait-for-pooled-connection timeouts |
| `JWKS_TIMEOUT_SECONDS` | `5` | FastAPI | Timeout for fetching Keycloak's signing keys (`503` on expiry) |
| `SECRET_TTL_SECONDS` | `600` | FastAPI | Default unread secret TTL (10 minutes) |
| `SECRET_TTL_MIN_SECONDS` | `300` | FastAPI | Minimum secret TTL (5 minutes) |
| `SECRET_TTL_MAX_SECONDS` | `86400` | FastAPI | Maximum secret TTL (24 hours) |
| `MAX_PAYLOAD_BYTES` | `65536` | FastAPI | Maximum ciphertext size (64 KB) |
| `TRUSTED_PROXIES` | `127.0.0.1/32,::1/128` (compose: private ranges) | FastAPI | Proxies whose `X-Forwarded-For` is trusted to identify the client for rate limits and audit |
| `TRAEFIK_WEB_PORT` | `80` | Traefik | Host HTTP ingress port |
| `TRAEFIK_DASHBOARD_PORT`| `8080` | Traefik | Host port for Traefik dashboard |

---

## End-to-End Hybrid Encryption

SecretShare implements zero-knowledge encryption directly inside the browser using standard Web Crypto primitives:

1. **Device Key Registration**:
   - Each authenticated user generates an RSA-OAEP key pair in their browser.
   - The key pair is stored in IndexedDB (the private key is currently generated as extractable, see R-02 in `api/docs/security/risk-register.md`); the public key is registered with the backend at `POST /api/keys/register`.
2. **Secret Creation (Sender)**:
   - Sender fetches the recipient's active device public keys from `GET /api/keys/{user_id}`.
   - Sender generates a random **AES-256-GCM** content encryption key (CEK).
   - The secret payload is encrypted with the CEK.
   - Sender encrypts the CEK for each recipient device using RSA-OAEP.
   - The encrypted payload is posted to `POST /api/secrets`.
   - The sender receives the `payload_id` and a direct shareable link (`https://<domain>/?id=<payload_id>`) with a copy button.
3. **Secret Retrieval (Recipient)**:
   - Recipient accesses the shareable link (or pastes the payload ID into the manual retrieval field).
   - A non-destructive existence check runs (`POST /api/secrets/exists`), and if valid, displays the **Burn-After-Reading Warning** notice modal.
   - If not authenticated, the recipient is prompted to log in via Keycloak.
   - Upon clicking "Reveal & Burn", the recipient calls `POST /api/secrets/reveal` with their Bearer token.
   - The payload is burned atomically from Redis (one-time read).
   - Recipient decrypts the CEK using their device private key and decrypts the secret plaintext in the browser.

---

## Design Decisions and Trade-offs

- **Modular monolith.** FastAPI keeps storage, authorization, and auditing in separate modules within one API deployment. This keeps deployment simple and makes module boundaries explicit.
- **Keycloak and Traefik.** Keycloak owns sessions and issues tokens. Traefik routes the app, API, and login through one origin. Redirect URIs and proxy settings therefore need to match each environment.
- **Redis and one-time reveal.** TTLs expire unread ciphertext. A Lua script checks the recipient and deletes the envelope atomically, so concurrent reveals can deliver it at most once.
- **Availability during dependency failures.** The rate limiter allows requests through if Redis cannot enforce the limit. Audit writes can fail without blocking a reveal. These choices favor availability at the cost of temporary rate-limit enforcement or incomplete audit records.

## Known Limitations

- Device private keys are extractable. The design trusts the JavaScript served to the browser and the browser environment storing those keys.
- The API sees routing metadata, including the recipient, TTL, and ciphertext size. Authorization uses recipient ownership.
- JWT issuer validation uses `KEYCLOAK_ISSUER` (normalizing default `:80`/`:443` equivalents) and the imported realm configures explicit redirect URIs, `bruteForceProtected`, `sslRequired: external`, and no hard-coded end-user password.
- Permanent legacy staging (`deploy-staging.yml`) was retired because it failed on the remote host; the local Docker Compose stack is the primary exam deployment path (with `deploy-manual.yml` available for manual Tailscale deployment).

## Security Improvements

- **AUD-6.** Reveal and existence checks send the secret ID in the request body. Access logs redact IDs in legacy paths and omit query strings. See the [before-and-after log evidence](api/docs/security/evidence/aud-6-access-log.md).
- **CSP.** The web app sends a per-request script nonce. The production CSP suite checks the headers and page markup, and the [browser evidence](docs/security/evidence/csp-console-evidence.txt) records the enforcement check.

For route methods, authentication, payloads, and error codes, see the [API contract](api/docs/architecture/api-contract.md).

---

## Running Automated Tests

After installing the dependencies below, run the quick check for your change from the repository root.

```text
python scripts/check.py api
python scripts/check.py web
```

The API check runs pytest and prints skip reasons. The web check generates Next.js route types, checks TypeScript, and runs the crypto unit tests. The [CI workflows](#cicd--deployment-workflows) also cover the datastores, live OAuth, TLS, and the production web build and CSP.

### API Tests

Install the test dependencies in the Python environment you use to run the checks.

```bash
cd api
python -m pip install -r requirements-dev.txt
```

For a focused check, run `python -m pytest tests/test_api.py -k readiness -q` from `api/`.

For the datastore-backed tests, use dedicated PostgreSQL and Redis test instances. From `api/`, export both test URLs and apply the schema before running the check from the repository root. See the [API workflow](.github/workflows/test-api.yml) for the service setup.

```bash
export TEST_DATABASE_URL='postgresql+asyncpg://secretshare:<test-password>@127.0.0.1:5432/secretshare'
export TEST_REDIS_URL='redis://127.0.0.1:6379/0'
DATABASE_URL="$TEST_DATABASE_URL" python -m alembic upgrade head
cd ..
python scripts/check.py api
```

The database and Redis integration cases skip when their corresponding test URLs are unset.

### TLS Certificate & Configuration Tests
```bash
cd api
pytest tests/test_tls.py -v
```

### Live OAuth Integration Tests
```bash
# Requires running Docker stack
cd api
python -m pytest -v -m integration tests/test_oauth_integration.py
```

### Web Tests

Use Bun 1.4.5 and Node.js 22.18 or later. Install from the lockfile.

```bash
cd web
bun install --frozen-lockfile
```

For a focused crypto check, run `bun run test:unit` from `web/`. For CSP, start the production stack and run the security tests from `web/` with its URL.

```bash
CSP_TEST_URL=http://localhost bun run test:security
```

### API Health Probes

The Docker image uses `GET /health` for liveness. It returns `200` when the API can answer an HTTP request, even during a datastore outage.

The CI and preview deployment smoke tests use `GET /api/health/ready` through the proxy. The API checks Redis with `PING` and PostgreSQL with `SELECT 1` in parallel, allowing up to three seconds per check. It returns `200` with `status: ready` when both reply, or `503` with `status: not_ready` and a status for each dependency. A development instance without a configured PostgreSQL database also reports `503` on readiness.

### API Logs

Use `docker compose logs -f api` to inspect API logs. Each application and Uvicorn log entry includes a UTC timestamp, level, logger name, and request ID. Responses carry the same ID in `X-Request-ID`. Startup and shutdown entries use `-` as the request ID.

---

## CI/CD & Deployment Workflows

GitHub Actions workflows are defined in [`.github/workflows/`](.github/workflows/):

1. **API & Security Tests** ([`test-api.yml`](.github/workflows/test-api.yml)):
   - Runs on pull requests and pushes to development branches (`main`, `develop`, `feat/**`).
   - Executes `ruff check` linting, database migrations, unit & security tests, and live OAuth integration tests.
   - Publishes JUnit XML test reports, Cobertura coverage XML artifacts, and step summaries to `$GITHUB_STEP_SUMMARY`.
2. **TLS Verification** ([`test-tls.yml`](.github/workflows/test-tls.yml)):
   - Verifies certificate generation script, permissions, SSL contexts, and TLS settings.
   - Generates coverage reports and JUnit artifacts.
3. **Web Tests** ([`test-web.yml`](.github/workflows/test-web.yml)):
   - The `Run web tests` check runs on pushes and pull requests. It checks TypeScript, runs the crypto unit tests, and checks CSP against the standalone production build.
   - Download `web-test-results` from the workflow run for JUnit reports and the production server log.
4. **Security & Dependency Audit** ([`security.yml`](.github/workflows/security.yml)):
   - Runs Gitleaks secret scanner on full Git history to prevent credential leaks.
   - Performs Python SCA via `pip-audit` on `api/requirements.txt`.
   - Performs frontend dependency auditing via `bun audit` on `web/bun.lock`.
5. **Ephemeral PR Previews** ([`deploy-preview.yml`](.github/workflows/deploy-preview.yml)):
   - Automatically provisions an isolated preview stack per pull request on the staging server via Tailscale.
   - Provides full HTTPS on a dedicated subdomain (`https://pr-<N>.<domain>/`).
   - Runs automated end-to-end smoke tests (auth, secret lifecycle, routing).
6. **Manual Tailscale Deployment** ([`deploy-manual.yml`](.github/workflows/deploy-manual.yml)):
   - **Manually executable via `workflow_dispatch`**: Deploys a selected branch to a host over Tailscale SSH, provisions mock users, and runs post-deployment verification.
   - Legacy `deploy-staging.yml` was retired in favor of running the base `docker-compose.yml` stack locally for the exam demo.

### Branch Protection & Merge Enforcement (`main`)

To ensure stability and prevent broken builds or regression on `main`:
- **No Direct Pushes**: Direct pushes to `main` are rejected. All changes must be proposed via pull requests.
- **Required Status Checks**: Merging requires passing status checks:
  - `Run API tests` (`test-api.yml`)
  - `Run OAuth live integration tests` (`test-api.yml`)
  - `Run TLS tests` (`test-tls.yml`)
  - `Run web tests` (`test-web.yml`)
  - `Secret scanning (Gitleaks)` (`security.yml`)
  - `Python dependency audit (pip-audit)` (`security.yml`)
  - `Frontend dependency audit (bun audit)` (`security.yml`)
- **Strict Linear History**: Branches must be up to date with `main` before merging.
- **Audit Evidence**: Detailed policy settings and rejection evidence are documented in [branch-protection-rules.md](docs/security/evidence/branch-protection-rules.md).

### Test Reports

Open the run in GitHub Actions to view job results and failures. Web CI uploads `web-test-results` with JUnit XML and the production server log. The [CI reporting branch's API run](https://github.com/owhowh0/secretshare/actions/runs/45686596951) shows the API and OAuth test artifacts, and its [TLS run](https://github.com/owhowh0/secretshare/actions/runs/45686597008) shows the TLS artifacts.
