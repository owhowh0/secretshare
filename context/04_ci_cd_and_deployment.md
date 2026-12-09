# CI/CD & Deployment

Four GitHub Actions workflows cover push checks, PR integration, temporary previews, and persistent deployment.

| Workflow | Trigger | Evidence |
| --- | --- | --- |
| [CI](../.github/workflows/ci.yml) | Push | Lint, dependency and secret scans, API and TLS tests, production web build and CSP tests |
| [PR Integration](../.github/workflows/pr-integration.yml) | PR opened, updated, or reopened | Live Keycloak tokens and OAuth API requests against a Compose stack |
| [PR Preview Deployment](../.github/workflows/deploy-preview.yml) | Eligible same-repository PR opened, updated, reopened, or closed | Deployed HTTPS stack, readiness, post-deploy smoke results, and teardown on close |
| [Manual Deploy](../.github/workflows/deploy-manual.yml) | `workflow_dispatch` | Persistent deployment plus readiness, user provisioning, and smoke results |

## 1. Push checks and PR integration

**Push CI** runs Ruff, Next.js type generation and TypeScript checking, Gitleaks, `pip-audit`, and `bun audit`. The API test job depends on API lint, while the web test job depends on web typechecking. The scan jobs run independently.

| Job | What it runs | Artifact |
| --- | --- | --- |
| Run API & TLS tests | Starts PostgreSQL and Redis runner services, applies Alembic head, and runs pytest including the security and TLS suites. A separate check rejects skipped security cases. | `api-test-results` with JUnit and coverage |
| Run web tests | Runs the five crypto unit tests, builds Next.js for production, and tests CSP and HTML nonces against its standalone HTTP server. | `web-test-results` with JUnit reports and the Next.js server log |
| Run OAuth live integration tests | Builds the Compose stack on the PR runner, provisions `testuser`, checks routing, readiness, and the realm at `http://localhost:3000`, then runs the marked OAuth integration tests. This is the separate PR workflow. | `oauth-test-results` with JUnit and coverage |

JUnit and coverage summaries for API and OAuth tests are displayed on their Actions runs. The PR integration stack uses the production defaults. Its routing checks expect Swagger and the OpenAPI schema to return `404`. [CI commands](../.github/workflows/ci.yml) · [Integration commands](../.github/workflows/pr-integration.yml)

## 2. PR preview

The workflow deploys PRs from this repository opened by an owner, member, or collaborator. It connects to the staging host over Tailscale. Each PR gets a separate worktree and a Compose project named `pr-<N>`.

1. **Deploy.** Check out the PR head, generate or reuse the preview environment, and register the exact Keycloak callback. Start Compose with the base file and preview overlay. Tailscale Serve forwards the PR's hostname to `web:3000`, and the deploy job waits for Web, API readiness, and the Keycloak realm.
2. **Verify.** Provision `testuser` and run the smoke suite against the preview HTTPS URL. The preview API runs in development mode, so the docs check expects `200` for Swagger and the OpenAPI schema.
3. **Notify.** Post the preview URL only after deploy and verification succeed.
4. **Cleanup.** When the PR closes, remove its isolated containers, volumes, worktree, and local hostname entry.

The deploy log ends with `Preview deployment ready!` after readiness. The verify log ends with `Preview verification tests passed successfully!` after the smoke suite. The workflow checks both markers. [Preview workflow](../.github/workflows/deploy-preview.yml) · [Preview Compose helper](../.github/scripts/docker_preview.sh)

## 3. Persistent manual deploy

The manual workflow uses Tailscale SSH, defaults to `devuser@staging-server`, and manages the checkout at `$HOME/secretshare` under a Compose project scoped to the SSH user. The `ref` input selects the revision, and the checkout currently resolves it as `origin/<ref>`. Use a branch available on that remote.

The deploy job generates `docker-compose.home.yml`, binds Next.js to `127.0.0.1:3000`, and configures the public Keycloak URLs and callback. Pangolin provides the public ingress separately. The verification job provisions the test account, optionally seeds three mock accounts, and runs the smoke suite with docs disabled. [Manual workflow](../.github/workflows/deploy-manual.yml) · [Generated override](../.github/scripts/docker_manual.sh)

## 4. Readiness and smoke scripts

| Script | Purpose |
| --- | --- |
| [docker_stack.sh](../.github/scripts/docker_stack.sh) | Creates temporary CI credentials, starts the integration stack, reports logs, and tears down the isolated stack. |
| [wait_services_ready.sh](../.github/scripts/wait_services_ready.sh) | Polls the web page, API datastore readiness, and the Keycloak realm. Prints diagnostics on timeout. |
| [run_smoke_suite.sh](../.github/scripts/run_smoke_suite.sh) | Runs the four smoke checks below and removes the temporary token file on exit. |
| [test_web_routing.sh](../.github/scripts/test_web_routing.sh) | Checks page delivery and static assets. |
| [test_api_docs.sh](../.github/scripts/test_api_docs.sh) | Checks API liveness, readiness, and Swagger/OpenAPI visibility based on `EXPECT_DOCS`. |
| [test_auth_keycloak.sh](../.github/scripts/test_auth_keycloak.sh) | Checks NextAuth providers and Keycloak discovery, acquires a token with `secretshare-test`, and checks `/api/me` success and `401` responses. |
| [test_secret_lifecycle.sh](../.github/scripts/test_secret_lifecycle.sh) | Checks one-time reveal, survival after a denied request, and custom and invalid TTLs with synthetic envelopes. |

The live OAuth job and smoke suite use an automated token flow. The [browser walkthrough](../README.md#quick-start) exercises interactive PKCE sign-in and encryption and decryption in the browser.

## 5. Review checks on the revision under test

Review push CI and PR Integration for the specific PR head. Review the preview's Deploy and Verify jobs when the change affects deployment or runtime wiring. The branch-protection document lists the intended checks. Required-check enforcement is configured in GitHub repository settings. [Branch protection evidence](../docs/security/evidence/branch-protection-rules.md)
