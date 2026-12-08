# CI/CD & Deployment

Three multistage GitHub Actions workflows live in `.github/workflows/`, backed by shared helper scripts in `.github/scripts/`.

| Workflow | Trigger | Stages |
| :--- | :--- | :--- |
| `ci.yml` | All pushes (`push`) | **1. Lint & Security** (`api-lint`, `web-typecheck`, `secret-scan`, `pip-audit`, `web-audit`) → **2. Tests** (`api-tests` [includes TLS], `web-tests`) |
| `pr-integration.yml` | Pull requests (`opened`, `synchronize`, `reopened`) | Full-stack Docker Compose OAuth live integration tests (`oauth-integration`) |
| `deploy-preview.yml` | PR opened / synchronize / reopened / closed | **1. `deploy`** (worktree, `.env`, `docker-compose.preview.yml`, Tailscale Serve) → **2. `verify`** (provision user + `run_smoke_suite.sh`) → **3. `notify`** (summary + PR comment); `cleanup-preview` on close |
| `deploy-manual.yml` | **`workflow_dispatch` only** | **1. `deploy`** (sync `$HOME/secretshare`, `docker-compose.home.yml`, readiness) → **2. `verify`** (provision users + `run_smoke_suite.sh`) |

---

## 1. `ci.yml` & `pr-integration.yml` (Multistage CI)

### Stage 1: Lint & Security Scans (Parallel)
- **`api-lint`**: Python 3.12 + `ruff==0.8.4` (`ruff check app tests`).
- **`web-typecheck`**: Node 22 + Bun `1.4.5` (`bunx next typegen && bunx tsc --noEmit`).
- **`secret-scan`**: Gitleaks (`gitleaks/gitleaks-action@v2`) full history scan (`fetch-depth: 0`) against `.gitleaks.toml`.
- **`pip-audit`**: Scans `api/requirements.txt` against PyPI/OSV vulnerability databases.
- **`web-audit`**: Scans frontend dependencies in `web/bun.lock` (`bun audit`).

### Stage 2: Unit, Security & TLS Tests (`needs` on Stage 1)
- **`api-tests`** (`needs: [api-lint]`):
  - Service containers: `postgres:16` and `redis:7`.
  - Runs `alembic upgrade head` and `pytest -q --strict-markers` across all API, security, and TLS tests (`tests/test_tls.py` is now included here rather than in a separate workflow).
  - **Skip gate:** runs `pytest tests/security` again and fails if anything was skipped.
  - Publishes JUnit XML (`test-results/junit.xml`), Cobertura coverage XML (`test-results/coverage.xml`), and `$GITHUB_STEP_SUMMARY` via `.github/scripts/report_summary.py`.
- **`web-tests`** (`needs: [web-typecheck]`):
  - Runs crypto unit tests (`tests/unit/crypto.test.mjs`), builds the production Next.js app, and runs CSP tests (`tests/security/csp.test.mjs`) against the standalone server. Uploads `web-test-results`.

### Stage 3: Full-Stack Integration (`pr-integration.yml`, PRs only)
- **`oauth-integration`**:
  - Runs on `pull_request` (`opened`, `synchronize`, `reopened`) so it never triggers on branch pushes or merges to `main`, and never duplicates or cancels `ci.yml`.
  - Uses Buildx GHA caching and `.github/scripts/docker_stack.sh` (`ci-env`, `up --no-build`, `logs`, `down`) to manage the `docker-compose.yml` stack (`db`, `keycloak`, `web`, `api`).
  - Provisions `testuser` via `scripts/provision-keycloak-user.sh --no-otp`.
  - Runs `test_web_routing.sh`, `test_api_docs.sh` (verifying `/api/docs` returns `404` in production), and a realm check against `http://localhost:80`.
  - Runs `pytest -v -m integration tests/test_oauth_integration.py` with JUnit + coverage reporting.

---

## 2. `deploy-preview.yml` (Multistage PR Previews)

Runs only for PRs from this repository whose author is `OWNER`, `MEMBER` or `COLLABORATOR`.

1. **Stage 1 — `deploy`**: Connects via `tailscale/github-action@v4`, syncs `/opt/secretshare/worktrees/pr-<N>` to `pull/<N>/head`, writes `.env` (reusing existing secrets if present), patches `tailscale/serve.json` (proxying directly to `http://web:3000`) and `keycloak/realm-export.json`, runs `docker compose -p pr-<N> -f docker-compose.yml -f docker-compose.preview.yml up -d --build` (retrying after `down -v` on failure), calls `.github/scripts/sync_keycloak_redirect.sh`, activates `tailscale serve` for :443 and :80, updates `/etc/hosts`, and waits for readiness via `.github/scripts/wait_services_ready.sh`.
2. **Stage 2 — `verify`** (`needs: deploy`): Provisions `testuser` and runs `.github/scripts/run_smoke_suite.sh` against `https://<PR_HOSTNAME>`.
3. **Stage 3 — `notify`** (`needs: [deploy, verify]`): Writes the step summary and posts/updates the sticky PR comment with preview links.
4. **Teardown (`cleanup-preview`, on PR close)**: `docker compose -p pr-<N> down -v`, removes the worktree and branch, and cleans `/etc/hosts`.

---

## 3. `deploy-manual.yml` (Multistage Manual Deploy)

Triggered via `workflow_dispatch` with optional `ref` and `seed_mock_users`:
1. **Stage 1 — `deploy`**: Syncs `$HOME/secretshare`, initializes `.env`, writes `docker-compose.home.yml` (`127.0.0.1:3000:3000`), runs `docker compose up -d --build --wait`, syncs Keycloak redirect URI via `.github/scripts/sync_keycloak_redirect.sh`, and waits for readiness.
2. **Stage 2 — `verify`** (`needs: deploy`): Provisions `testuser` (and optional mock 2FA users) and runs `.github/scripts/run_smoke_suite.sh`.

---

## 4. Shared CI/CD & Smoke Scripts (`.github/scripts/`)

| Script | Purpose |
| :--- | :--- |
| `docker_stack.sh` | CI Docker Compose lifecycle (`ci-env`, `up`, `logs`, `down`) |
| `docker_preview.sh` | Preview Docker Compose + Tailscale Serve lifecycle (`up`, `down`) |
| `docker_manual.sh` | Manual persistent Docker Compose override & launch (`up`) |
| `sync_keycloak_redirect.sh` | Idempotently registers exact callback URI in Keycloak's Postgres DB and drops `*` wildcard |
| `run_smoke_suite.sh` | Runs the 4 smoke checks below in sequence and cleans up `.token_tmp` |
| `wait_services_ready.sh` | Polls `/`, `/api/health/ready` and `/keycloak/realms/secretshare` until all return 200 |
| `test_web_routing.sh` | HTML and Next.js asset delivery |
| `test_api_docs.sh` | `/api/health`, `/api/health/ready`, `/api/docs` & `/api/openapi.json` (`200` in dev/preview, `404` when `EXPECT_DOCS=false`) |
| `test_auth_keycloak.sh` | NextAuth providers, OIDC discovery, password grant via `secretshare-test`, `/api/me`, 403 without token, 401 with bad token |
| `test_secret_lifecycle.sh` | Recipient lifecycle, denied reveals don't burn, and TTL validation |
| `report_summary.py` | Renders JUnit & Cobertura coverage markdown tables to `$GITHUB_STEP_SUMMARY` |

---

## 5. Branch Protection & Merge Policies

Targets `main` (requires repository admin activation in GitHub Settings):
- Direct pushes to `main` are rejected; all merges require a Pull Request with approved reviews and strict linear history.
- Mandatory status checks before merge (`ci.yml`):
  - `API Lint (Ruff)`
  - `Web Typecheck`
  - `Secret scanning (Gitleaks)`
  - `Python dependency audit (pip-audit)`
  - `Frontend dependency audit (bun audit)`
  - `Run API & TLS tests`
  - `Run web tests`
  - `Run OAuth live integration tests`
- Evidence and reproduction documented in `docs/security/evidence/branch-protection-rules.md`.
