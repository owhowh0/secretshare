# Working Conventions

## 1. Verify changes

Start with the focused check for the area you touched, followed by the relevant quick check from the repository root.

```sh
python scripts/check.py api
python scripts/check.py web
```

The API check runs pytest and reports skip reasons. It excludes the live OAuth marker and the separate TLS file. Datastore-backed tests need dedicated test URLs. The web check runs route type generation, TypeScript checking, and the crypto unit tests. [Test prerequisites and full-suite commands](../README.md#running-automated-tests)

When changing an API contract, update the contract, server tests, web caller, and smoke scripts together. For a docs change, verify file links and commands against the current workflow and configuration. [Repository guide](../AGENTS.md#rules-for-changes)

## 2. Test fixtures and results

- Use [api/tests/fakes.py](../api/tests/fakes.py) to run the real secret service with a test store. `make_secret_service` wires the service, `secret_body` builds a valid create request, and `recipient_claims` can override API identity in a test.
- [API security tests](../api/tests/security/) cover invariants such as one-time delivery and response parity. CI starts Redis and PostgreSQL for the tests that need real stores and fails if the security tests are skipped.
- Use the [web crypto tests](../web/tests/unit/crypto.test.mjs) for encryption and decryption behavior and the [CSP tests](../web/tests/security/csp.test.mjs) for headers and nonces from the production build.
- Record what ran, the tested commit, and any skip reasons. For PRs, check the push CI and PR Integration results for the same revision. `gh pr checks <number>` and `gh run view <run-id> --log` can show the job results when GitHub access is configured. [Checks and artifacts](04_ci_cd_and_deployment.md#1-push-checks-and-pr-integration)

## 3. Preview and hosted logs

Confirm the relevant preview passed both **Deploy Preview Stack** and **Verify Preview E2E Smoke Suite**. The first verifies readiness, and the second checks routing, authentication, and secret lifecycle. [Preview stages](04_ci_cd_and_deployment.md#2-pr-preview)

Staging access uses Tailscale and requires the appropriate tailnet permissions. For an authorized read-only check, start with the job diagnostics or inspect Compose service status and logs in the preview worktree using the base and preview Compose files and the PR's project name. Use `X-Request-ID` when sharing a failing API request with the team.

## 4. Git and pull requests

- Use Conventional Commits with a scope when it helps, for example `fix(api)` or `docs(context)`. Keep commit authorship accurate.
- Review the actual required checks on GitHub before merging. The workflow files define the jobs, and repository settings determine which are enforced.
- For stacked PRs, retarget the dependent PR to its new base before deleting the original base branch.

## 5. Windows development

Run the provisioning and smoke scripts in Bash. [The Git attributes](../.gitattributes) keeps shell scripts on LF so Linux containers can run them from Windows checkouts. If an older checkout reports `/bin/bash^M: bad interpreter`, check the line endings of the script mounted into the container.
