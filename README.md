# SecretShare

SecretShare lets you send a message that only its intended recipient can retrieve, once. The sender’s browser encrypts the message before uploading it. Opening the share link checks whether the message is available. Choosing **Reveal & Burn** consumes it.

## Architecture and network topology

The browser reaches the local stack at `http://localhost:3000`. Next.js serves the UI, handles sessions with NextAuth, and forwards requests to the services below. Ports inside the box are container ports.

```mermaid
flowchart TD
    Browser["Browser · encrypts and decrypts"]
    subgraph Stack["Docker Compose network"]
        Web["Next.js · web:3000"]
        API["FastAPI · api:8000"]
        Auth["Keycloak · keycloak:8080"]
        Cache[("Redis · redis:6379")]
        DB[("PostgreSQL · db:5432")]
        Web -->|"Secret and device-key requests"| API
        Web -->|"/keycloak · sign-in"| Auth
        API -->|"Fetch token verification keys"| Auth
        API -->|"TLS · expiring ciphertext"| Cache
        API -->|"TLS · public keys and audit events"| DB
        Auth -->|"TLS · identity database"| DB
    end
    Browser -->|"HTTP · host port 3000"| Web
```

Pull-request previews use the same application entry point. Tailscale Serve accepts HTTPS and forwards traffic to `web:3000`. [Compose services](docker-compose.yml) · [Routing rules](web/next.config.ts) · [Preview ingress](tailscale/serve.json)

## How sharing works

When the recipient first signs in with Keycloak, their browser registers a public device key and keeps the private key in IndexedDB. The sender can then address a message to that recipient’s username.

```mermaid
sequenceDiagram
    participant S as Sender browser
    participant A as FastAPI
    participant D as Redis
    participant R as Recipient browser
    S->>A: Look up recipient’s device keys
    A-->>S: Public key for each registered device
    S->>S: Encrypt message with a fresh AES key
    S->>S: Wrap AES key for each recipient device
    S->>A: Upload ciphertext and wrapped keys
    A->>D: Store with expiry (default 10 min)
    A-->>S: Secret ID
    S->>R: Share link containing the ID
    R->>A: Open link and check availability
    A->>D: Check existence (keeps the message)
    A-->>R: Available
    R->>A: Confirm reveal with access token
    A->>D: Match recipient and delete atomically
    D-->>A: Encrypted message and wrapped keys
    A-->>R: Return them once
    R->>R: Unwrap AES key with device private key
    R->>R: Decrypt message locally
```

The sender’s browser encrypts the message once with AES-256-GCM. For each registered recipient device, it encrypts a copy of the AES key with that device’s RSA-OAEP public key. This lets any of those devices open the same message.

The share link (`/?id=<payload_id>`) contains only the lookup ID. Anyone with the link can check availability. To reveal, FastAPI identifies the caller from their Keycloak access token. A different user gets `403` and leaves the message intact. Once the message expires or is consumed, reveal returns `404`.

**Use a browser profile that was registered before the message was sent.** Decryption happens after the server has deleted the message. A newly registered device can consume it and still be unable to read it.

The server can see the recipient, expiry, and ciphertext size. [API contract](api/docs/architecture/api-contract.md) · [Cryptographic specification](api/docs/architecture/crypto-spec.md)

## Quick start

From a fresh checkout, use Docker with Compose v2 or later, Bash, OpenSSL, Python 3, and curl. Run these commands from the repository root.

```sh
sh scripts/init-env.sh
docker compose up -d --build --wait db keycloak web api
curl -fsS http://localhost:3000/api/health/ready
bash scripts/provision-keycloak-user.sh --no-otp
```

The first command generates credentials in `.env`. The readiness check returns `200` when both Redis and PostgreSQL respond. If it returns `503`, run `curl -sS http://localhost:3000/api/health/ready` to see which dependency is unavailable.

Open [SecretShare on localhost](http://localhost:3000/), sign in as `testuser` using `TEST_USER_PASSWORD` from `.env`, and wait for **Device key registered**. Send a message to `testuser` and choose an expiry (5 minutes, 10 minutes, 1 hour, or 24 hours). Open the link in the same browser profile and choose **Reveal & Burn**. Reopen the link to verify that the message is gone. Stop the stack with `docker compose down`.

The default stack runs the API in production mode. For development with [Swagger UI](http://localhost:3000/api/docs), start it with the override below. [Environment template](.env.example)

```sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build --wait db keycloak web api
```

## Running automated tests

### API tests

From the repository root, use a Python 3.12 virtual environment.

```sh
python -m pip install -r api/requirements-dev.txt
python scripts/check.py api
(cd api && python -m pytest -q tests/test_tls.py)
```

The quick check skips datastore-backed cases when their test URLs are unset. To include them, export `TEST_DATABASE_URL` and `TEST_REDIS_URL` for dedicated test instances, run `(cd api && DATABASE_URL="$TEST_DATABASE_URL" python -m alembic upgrade head)`, then repeat the quick check. The [CI workflow](.github/workflows/ci.yml) shows the service configuration.

### Web tests

Use Bun 1.4.5 and Node.js 22.18 or later. The quick check generates route types, checks TypeScript, and runs the browser crypto unit tests.

```sh
(cd web && bun install --frozen-lockfile)
python scripts/check.py web
```

With the default stack running, use `(cd web && CSP_TEST_URL=http://localhost:3000 bun run test:security)` to check the production content security policy. The [PR integration workflow](.github/workflows/pr-integration.yml) shows the environment and pytest command for live OAuth tests.

## CI and deployment

[Push CI](.github/workflows/ci.yml) runs linting, security scans, API and TLS tests, and a production web build with CSP checks. Pull requests also run live OAuth and routing tests. Open the corresponding Actions run to download its test reports.

[Eligible same-repository pull requests](.github/workflows/deploy-preview.yml) get an HTTPS preview through Tailscale Serve. The workflow runs smoke tests, posts the preview link, and removes the stack when the PR closes. A separate [manual deployment workflow](.github/workflows/deploy-manual.yml) deploys a selected branch or tag.

## Security notes

Reveal and existence checks send the secret ID in the request body to keep it out of API request URLs. Device private keys stay in the browser but are extractable. Rate limiting can be skipped during a Redis error, and a failed audit write can leave an event unrecorded. [Access-log evidence](api/docs/security/evidence/aud-6-access-log.md) · [CSP evidence](docs/security/evidence/csp-console-evidence.txt) · [Risk register](api/docs/security/risk-register.md)
