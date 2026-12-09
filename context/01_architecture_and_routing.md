# Architecture & Routing

Next.js is the browser-facing entry point. It serves the UI and forwards selected requests to FastAPI and Keycloak on the Compose network. The main [README](../README.md#architecture-and-network-topology) diagrams the connections.

## 1. Components

| Service | Technology | Responsibility |
| --- | --- | --- |
| `web` | Next.js 15 App Router, React 19, NextAuth v5 | Web UI, browser encryption and decryption, sign-in sessions, and routing. Listens on container port `3000`. |
| `api` | FastAPI, Python 3.12, Uvicorn | Secret lifecycle, public device keys, and audit. The image applies Alembic migrations before launching `app.server` on port `8000`. |
| `redis` | Redis 7 | Expiring encrypted envelopes (`s:<payload_id>`) and rate-limit counters. Listens on TLS port `6379`. Snapshot and append-only persistence are disabled in Compose. |
| `db` | PostgreSQL 16 | The application database stores users, device keys, and audit events. A separate database in the same instance stores Keycloak state. Listens on port `5432`. |
| `keycloak` | Keycloak 26 | OIDC provider for the `secretshare` realm. Serves `/keycloak` on container port `8080`. |
| `tls-init` | Alpine and OpenSSL | Generates the internal CA and datastore certificates in the shared `tls-certs` volume. |
| `tailscale` | Tailscale Serve, preview only | Joins the tailnet as `pr-<N>`, accepts HTTPS, and forwards traffic to `web:3000`. |

### Internal TLS

- `tls-init` runs [tls/generate.sh](../tls/generate.sh). The API image defaults to `REDIS_URL=rediss://redis:6379/0` and `TLS_CA_CERT=/certs/ca.crt`. Redis takes TLS connections only in Compose. [Compose services](../docker-compose.yml) · [API image](../api/Dockerfile)
- With the mounted CA, the API checks the certificate chain for Redis and PostgreSQL, including the connection Alembic uses. Hostname verification is disabled for those connections. Keycloak requires TLS for its PostgreSQL connection via `sslmode=require`. [Redis client](../api/app/storage/redis_store.py) · [PostgreSQL engine](../api/app/db/session.py) · [Keycloak configuration](../keycloak/keycloak.conf)
- TLS configuration and generated certificates are checked in the API and TLS CI job. [TLS tests](../api/tests/test_tls.py)

## 2. Compose environments

| Environment | Compose files | Browser entry point | API docs |
| --- | --- | --- | --- |
| Local production-like stack | [docker-compose.yml](../docker-compose.yml) | `http://localhost:3000`. Only the web port is published. | Disabled |
| Local development | Base plus [docker-compose.dev.yml](../docker-compose.dev.yml) | Same web URL. PostgreSQL and Redis are also published on loopback for local tools. | Enabled |
| PR preview | Base plus [docker-compose.preview.yml](../docker-compose.preview.yml) | `https://pr-<N>.<tailnet>.ts.net` through Tailscale Serve. The overlay clears the web host port mapping. | Enabled |
| Persistent hosted stack | Base plus generated `docker-compose.home.yml` | Public URL through Pangolin to `127.0.0.1:3000` on the host. | Disabled |

The base stack runs the API in production mode and Keycloak with `start --import-realm`. The dev and preview overlays set the API to development and run Keycloak with `start-dev --import-realm`. Next.js still runs a production build in its Docker image. [Web image](../web/Dockerfile) · [Deployment workflows](04_ci_cd_and_deployment.md)

## 3. Routes and health probes

| Browser path | Handler | Internal path |
| --- | --- | --- |
| `/` and Next.js assets | Next.js | UI and static files |
| `/api/auth/*` | NextAuth in Next.js | Session, login, and callback routes |
| `/api/secrets`, `/api/keys`, `/api/health` and their subpaths, plus `/api/me` | FastAPI through a Next.js rewrite | Corresponding path with the `/api` prefix removed |
| `/api/docs`, `/api/openapi.json` | FastAPI through a Next.js rewrite | `/docs` and `/openapi.json`, enabled according to API mode |
| `/keycloak` and `/keycloak/*` | Keycloak through a Next.js rewrite | The `/keycloak` prefix is preserved |

The rewrite table is defined in [next.config.ts](../web/next.config.ts). FastAPI's `root_path` describes its public prefix for generated URLs. `API_ROOT_PATH` overrides the default `/api`. The fallback `/pr-<PR_NUMBER>/api` applies when `PR_NUMBER` is passed to the API without an explicit root path. Current previews use separate hostnames and the `/api` prefix. [Settings](../api/app/core/config.py)

- **Liveness** is `GET /api/health` from the browser-facing URL. The API image probes its own `/health` directly on port `8000`.
- **Readiness** is `GET /api/health/ready`. It runs Redis `PING` and PostgreSQL `SELECT 1` in parallel with a three-second timeout per dependency. It returns `503` and dependency statuses if either check fails. Deployment readiness also checks the web page and Keycloak realm separately. [API probes](../api/app/main.py) · [Deployment probe](../.github/scripts/wait_services_ready.sh)

## 4. Configuration

Run `sh scripts/init-env.sh` once for a new checkout. It generates credentials from the [environment template](../.env.example). Compose interpolates its own variables from that file. For an API setting to override an image default, supply it to the API process or add it to the API service environment. [Local setup](../README.md#quick-start)

API runtime values come from [Settings](../api/app/core/config.py) using `pydantic-settings`. Environment variables override the API process's own `.env`. The configured values are validated and cached per process.

| Setting | Value or behavior |
| --- | --- |
| `ENVIRONMENT` | Settings defaults to `development`. In production, the database URL and Keycloak URL, realm, client ID, and issuer must resolve to nonempty values. |
| `PUBLIC_URL` | Compose uses it for NextAuth and Keycloak public URLs. The default local origin is `http://localhost:3000`. |
| `KEYCLOAK_URL` and `KEYCLOAK_ISSUER` | API connection address for JWKS and expected public token issuer respectively. [Authentication](02_authentication_and_keycloak.md#4-api-token-verification) |
| `SECRET_TTL_SECONDS`, `SECRET_TTL_MIN_SECONDS`, `SECRET_TTL_MAX_SECONDS` | Defaults are `600`, `300`, and `86400` seconds. Settings validates minimum ≤ default ≤ maximum. |
| `MAX_PAYLOAD_BYTES` | Default `65536` for the ciphertext string's UTF-8 size. The HTTP body middleware uses a separate limit with 1024 extra bytes. |
| `CREATE_RATE_LIMIT`, `RETRIEVE_RATE_LIMIT`, `RATE_LIMIT_WINDOW_SECONDS` | Defaults are 10 creates and 30 combined existence checks and reveals per IP in a 60-second window. |
| `TRUSTED_PROXIES` | Accepts a comma-separated list or JSON array of IPs or CIDRs. Settings defaults to loopback. Compose uses private Docker ranges. |
| Datastore and JWKS timeouts | In seconds, Redis connect and socket default to 3 and 5. PostgreSQL connect, command, and pool default to 5, 10, and 10. JWKS requests default to 5. |
| `LOG_LEVEL` and `AUDIT_ENABLED` | Defaults are `INFO` and `true`. API logs carry a server-generated request ID. |

The request schemas capture TTL and ciphertext bounds at import time so they appear in OpenAPI. The secret service also checks TTL against its settings before writing to Redis. [Secret schemas](../api/app/schemas/secrets.py) · [Secret service](../api/app/services/secrets.py)

## 5. Client IP behind the proxy

FastAPI's immediate peer is normally the Next.js container. [TrustedProxyMiddleware](../api/app/core/proxy.py) applies forwarded headers only when that peer matches `TRUSTED_PROXIES`. It reads `X-Forwarded-For` right to left and uses the first address outside the trusted ranges. If all hops are trusted, it uses the leftmost entry. An invalid entry encountered during lookup leaves the original peer in place. It also applies a recognized `X-Forwarded-Proto` from a trusted peer.

Uvicorn's proxy-header processing is disabled in [app.server](../api/app/server.py). The API uses the resolved `request.client.host` for Redis rate-limit buckets and audit records. Keep the configured ranges aligned with the proxy topology. [Rate limiter](../api/app/core/rate_limit.py) · [Proxy tests](../api/tests/test_proxy.py)
