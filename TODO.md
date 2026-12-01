# SecretShare final exam checklist

Start with the integration branch in Step 1. Most of the code is already on GitHub. The main work left is to combine the branches, finish the login configuration, set up the merge rules, and prove that the assembled project runs from a clean checkout.

[TEAM_SPLIT.md](TEAM_SPLIT.md) shows who owns each step and when repository or server access is needed. The original task numbers and estimates are retained from the audit handoff. S is about one to two hours and M is about half a day.

## What is already available

| Status as of December 1, 2026 | Tasks | Where to find the work |
| --- | --- | --- |
| Merged into `main` | T8, T9, T10, T11, T20 | `0cfcd4c` includes the [configuration changes](https://github.com/owhowh0/secretshare/pull/35) and [security documentation](https://github.com/owhowh0/secretshare/pull/33). Recheck them after merging. |
| Ready to bring in | T1, T4, T7, T12, T14, T15 | `feat/ci-cd-pipeline` at `915d4f5` includes `feat/security-auth`. See [API and live OAuth](https://github.com/owhowh0/secretshare/actions/runs/45686596951), [TLS](https://github.com/owhowh0/secretshare/actions/runs/45686597008), and [security checks](https://github.com/owhowh0/secretshare/actions/runs/45686597111). T12 and T15 have follow-up changes below. |
| Ready to bring in | T2, T3, T16, T17, T18, T19 | `feat/tests-health` at `fd9866a` passed [web](https://github.com/owhowh0/secretshare/actions/runs/46744521932), [API and live OAuth](https://github.com/owhowh0/secretshare/actions/runs/46744521528), and [TLS](https://github.com/owhowh0/secretshare/actions/runs/46744521582). Refresh the docs in Step 5. |
| Needs a change or decision | T5, T6, T13 | Enable required GitHub checks, verify or retire the hosted staging deployment, and finish the Keycloak login settings. |

## Step 1 Merge CI and login changes

1. From a clean working tree, fetch the latest branches with `git fetch origin`. Create an integration branch from the latest `origin/main`, for example with `git switch -c feat/exam-release origin/main`.
2. Merge `origin/feat/ci-cd-pipeline`. The merge includes the work from `feat/security-auth`.
3. When resolving Compose changes, keep the required credentials, production API settings, production Keycloak startup, and API resource limits already on `main`. Add the issuer and dashboard changes from the CI branch. Use the T8-T11 checks below to confirm the resulting configuration.

### T1 Save test reports in GitHub Actions (S)

Bring in the changes to `.github/workflows/test-api.yml` and `.github/workflows/test-tls.yml`, the `pytest-cov` dependency in `api/requirements-dev.txt`, and `.github/scripts/report_summary.py`. Keep the pass and fail counts and code coverage in the job summary, coverage in the pytest output, and the JUnit and coverage XML available for download. Coverage shows which application lines the tests executed.

**Done when** the API, live OAuth, and TLS jobs publish their summaries and the `api-test-results`, `oauth-test-results`, and `tls-test-results` downloads. A failing test still fails the job, and the upload step uses `if: always()` so any report pytest produced is available for diagnosis.

### T4 Make Python linting part of CI (S)

Keep the Ruff step in `.github/workflows/test-api.yml` and its dependency in `api/requirements-dev.txt`. From `api/`, run `ruff check app tests` and fix any lint issues introduced by the combined code.

**Done when** the command passes locally and a Ruff error would fail the CI job.

### T7 Check for secrets and vulnerable dependencies (S)

Bring in `.github/workflows/security.yml`, `.gitleaks.toml`, and the dependency updates from the CI branch. Keep the full-history Gitleaks check on pull requests and the Python and Bun dependency audits.

**Done when** all three jobs pass on the combined pull request, a Gitleaks finding would fail its job, and the security evidence links to the passing run.

### T12 Tell the API which Keycloak issuer to trust (S)

The issuer is the public Keycloak realm URL written into a login token. The API may use a different, internal URL to contact Keycloak. Keep the issuer check in `api/app/core/auth.py` and set `KEYCLOAK_ISSUER` on the **API service** in every Compose environment. In `docker-compose.preview.yml`, derive it from the preview hostname. The web service already has its own issuer setting.

**Done when** real login tokens work locally and in the preview, a token from an unexpected issuer gets a generic `401` response in the auth tests, and the production API refuses to start with its issuer setting missing.

### T14 Keep the Traefik dashboard private (S)

Bring in the dashboard changes to `docker-compose.yml` and `.github/workflows/deploy-preview.yml`. Keep the dashboard disabled or reachable only from the machine running the stack. Update the README to match the selected setting.

**Done when** a check from a second machine on the team's test network confirms the dashboard is unreachable while the application still opens normally.

### T15 Require login for public-key lookup (M)

Keep token verification for `GET /keys/{user_id}` in `api/app/api/routes/keys.py`. The shared bearer-token check in `api/app/core/auth.py` currently returns `403` when the token is missing. Change the lookup to return `401` for missing or invalid credentials and update `api/tests/test_keys.py` accordingly. Check that the lookup in `web/app/page.tsx` sends the signed-in user's bearer token.

**Done when** the lookup tests cover valid, missing, and invalid credentials and a signed-in user can send a secret through the browser. Verify that only the intended recipient can reveal it. Keep the explanation of this recipient-based access rule in `api/docs/security/security-controls.md`.

## Step 2 Merge tests, health checks, and logs

Merge `origin/feat/tests-health`. Keep the repository guide and local quick checks from this branch. Resolve conflicts using the checks below, then open a pull request targeting `main` so GitHub runs the combined checks. Bring in the README and API contract from this branch for Step 5.

Review `security/zap-scan` at `2435d4c` if you plan to use its changes. It overlaps with key lookup, device registration, API startup, and documentation routes. If the release disables Swagger and OpenAPI in production, keep the docs check in development and check readiness and application routing in production.

### T2 Build and test the web app in CI (M)

Keep `.github/workflows/test-web.yml` and its Bun version pin. The job installs from the lockfile, generates Next.js route types, checks TypeScript, runs the crypto unit tests, and builds and starts the production web app. Its final tests check the browser's Content Security Policy (CSP), which controls which scripts can run.

**Done when** the web job runs on pushes and pull requests, any failed step fails the job, and `web-test-results` contains the test reports and any server logs.

### T3 Keep the browser encryption tests (M)

Keep `web/tests/unit/crypto.test.mjs` in the web job. Run `bun run test:unit` from `web/` to check that a secret can be encrypted and decrypted, that the wrong key or changed data is rejected, and that encrypting twice produces different 12-byte IVs. An IV is a value used by the encryption algorithm so each encryption starts differently.

**Done when** all five tests pass locally and in T2.

### T16 Trace requests and redact sensitive data in API logs (M)

Keep `api/app/server.py` and the logging configuration and filters in `api/app/core/`. Each request should return an `X-Request-ID` the team can look up in the API logs. Keep timestamps, log levels, logger names, and the `LOG_LEVEL` setting. Redact secret IDs in legacy paths, query values, and raw exception details. Keep the route name `/secrets/exists` visible.

**Done when** the logging and redaction tests pass and the same request ID appears in a sample response and its log entry. Keep the `fd9866a` fix in `api/tests/security/test_secrets_invariants.py`. It compares the two reveal errors on status, body, and stable headers and also checks that each response has its own valid request ID.

### T17 Verify the API can serve real requests (S)

Keep the Docker probe in `api/Dockerfile` pointed at `/health` to check whether the API process is alive. Keep the deployment check pointed at `/api/health/ready` through Traefik to check whether the API can reach Redis and PostgreSQL.

**Done when** a healthy stack returns `200` from both checks. In `api/tests/test_api.py`, verify that a Redis or PostgreSQL failure leaves liveness at `200` and makes readiness return `503` with the failed dependency identified.

## Step 3 Finish the Keycloak login settings

### T13 Configure safe login redirects and demo accounts (M)

Keycloak's realm is the project's login configuration. Update `keycloak/realm-export.json`, `.github/workflows/deploy-preview.yml`, and the login tests together.

1. Update `redirectUris` to list the exact browser callback for local development and each hosted environment. Check the callback path in `web/auth.ts`. In the preview workflow, replace the current wildcard substitution with the exact callback derived from the preview hostname.
2. Set `bruteForceProtected` to `true` to limit repeated failed sign-in attempts. In hosted HTTPS environments, set `sslRequired` to `external`.
3. Set `directAccessGrantsEnabled` to `false` on the browser client. This turns off direct password-to-token requests and keeps browser sign-in through Keycloak. If live OAuth or the preview scripts use the password option, give it to a separate client used for testing.
4. Remove the hard-coded demo password from the realm export. Create the demo user with a generated password during setup. Update the sign-in instructions, `api/tests/test_oauth_integration.py`, and the preview login checks to use their setup credentials. The hosted environment operator should rotate or disable any old seeded account still in use.

**Done when** a new stack supports browser sign-in with the generated demo account, the live OAuth job passes, and a pull request preview can sign in and run its deployment checks.

## Step 4 Protect the main branch and decide where to deploy

### T5 Require passing checks before a merge (S)

Once GitHub lists the combined jobs on the pull request, a repository admin should require pull requests for `main` and select these required checks in the repository settings.

- `Run API tests`, `Run OAuth live integration tests`, `Run TLS tests`, and `Run web tests`
- `Secret scanning (Gitleaks)`, `Python dependency audit (pip-audit)`, and `Frontend dependency audit (bun audit)`

**Done when** the active rule blocks direct pushes and blocks a merge with a failed required check. Save evidence under `docs/security/evidence/` and link it from the README.

### T6 Verify hosted staging or choose a local exam deployment (M)

The exam allows the app to run locally in Docker Compose. Decide which environment the team will present. The last hosted staging run failed, and `feat/ci-cd-pipeline` has a workflow fix. [Staging run](https://github.com/owhowh0/secretshare/actions/runs/35628450170).

- **Hosted staging.** Keep the fix in `.github/workflows/deploy-staging.yml`. The staging operator verifies that the required environment values, including `AUTH_SECRET`, are configured and runs the workflow from `main`. Confirm `/api/health`, `/api/health/ready`, and `.github/scripts/test_web_routing.sh` pass after deployment. Link the successful run in the README.
- **Local Docker Compose.** Remove the permanent staging workflow and its README instructions. Record the decision in the release pull request and use the clean-start demo in Step 5 as deployment evidence.

## Step 5 Finish the docs and rehearse the exam

### T18 Check that the README can be followed from scratch (M)

Keep the setup, development and production instructions, architecture overview, and test commands already in `README.md`. Update the demo login instructions, the deployment choice, and how to find the CI reports. Keep `TEST_DATABASE_URL`, `TEST_REDIS_URL`, and the web test instructions.

Explain how the web app, API, Traefik, Keycloak, PostgreSQL, and Redis work together. Describe how Redis makes reveal a one-time action, why secret IDs are in request bodies, and the rate-limit and audit trade-offs. Keep the browser-key and metadata limitations and link the evidence for both security improvements. [AUD-6 access-log fix](api/docs/security/evidence/aud-6-access-log.md) and [CSP browser check](docs/security/evidence/csp-console-evidence.txt).

**Done when** a teammate can use the README alone to start a fresh Compose stack and complete the demo below.

### T19 Match the API contract to the running app (S)

Update `api/docs/architecture/api-contract.md` after the changes to login and key lookup. List each route's method, path, required credentials, request and response, status codes, and rate limits. Include the final key lookup status, request ID header, health endpoints, and where Swagger is available. Compare the contract with the OpenAPI schema in development if production disables it. If the team uses Swagger as the sole contract, link the development URL from the README and remove the redundant document.

**Done when** the written contract or linked Swagger matches the final implementation.

## Checks to repeat for changes already on main

| Task | What to verify on the combined branch |
| --- | --- |
| T8 Start from the README (S) | Generate the environment file and create `traefik-net` as documented. Start Compose and confirm a secret can be sent and revealed with the TLS Redis URL (`rediss://`). |
| T9 Supply secrets through the environment (S) | `scripts/init-env.sh` generates local values. Base and preview Compose require `AUTH_SECRET`, `POSTGRES_PASSWORD`, and `KEYCLOAK_ADMIN_PASSWORD`. Check that `docker compose config` fails with a clear error in a test environment with a required value missing. |
| T10 Keep development and production settings (M) | Base Compose uses `ENVIRONMENT=production` for the API and Keycloak's production start command. `docker-compose.dev.yml` supplies the development settings. Run the test proving that production startup rejects missing required configuration. |
| T11 Make slow services fail within a time limit (M) | Keep the configured Redis, PostgreSQL, Keycloak signing-key, and browser timeouts. Use the README test setup, run `python -m pytest tests/test_timeouts.py -q` from `api/`, and confirm the API resource limits in `docker compose config`. |
| T20 Keep the security documentation (S) | Keep the documentation and links from [PR #33](https://github.com/owhowh0/secretshare/pull/33). Open the linked evidence and make sure it still describes the release. |

## Final demo and evidence

- [ ] Start the chosen exam deployment from a clean checkout on the commit the team will present. For the local path, use fresh demo volumes and follow the README start commands.
- [ ] Sign in, send a secret, check that it exists, reveal it as the intended recipient, and show that the same link fails on a second reveal.
- [ ] Show both health endpoints, a response request ID that matches a log entry, and one security improvement with its test or before-and-after evidence.
- [ ] In the release pull request or notes, record the tested commit, the deployment choice, and the passing API, live OAuth, TLS, web, and security run links for that commit. Keep the [historical failed API run](https://github.com/owhowh0/secretshare/actions/runs/35603690360) as a demo of CI stopping on a failing test.
- [ ] When each remaining task passes its check, record its pull request, run, or demo evidence.

See the [original audit](AUDIT_REPORT.md) for the findings behind the checklist.
