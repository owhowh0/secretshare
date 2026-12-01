# SecretShare team handoff

The one remaining teammate is the release owner. They put the branch work together, finish the changes in [TODO.md](TODO.md), and run the final rehearsal. A repository admin enables the merge rules. The person with access to hosted staging or previews helps verify those environments when needed.

## What to do in order

1. **Start the release pull request.** Create a branch from `main`. Merge `feat/ci-cd-pipeline` first and `feat/tests-health` second. The CI branch already includes `feat/security-auth`. Keep the production setup and security docs that are already on `main`. Then open the pull request and review the combined checks. See [Step 1](TODO.md#step-1-merge-ci-and-login-changes) and [Step 2](TODO.md#step-2-merge-tests-health-checks-and-logs).
2. **Finish the login changes.** Set the preview API's Keycloak issuer, return `401` for unauthenticated key lookup, and finish the Keycloak realm settings and generated demo login. Run the browser login, live OAuth, and preview checks with this setup. See [T12](TODO.md#t12-tell-the-api-which-keycloak-issuer-to-trust-s), [T15](TODO.md#t15-require-login-for-public-key-lookup-m), and [T13](TODO.md#t13-configure-safe-login-redirects-and-demo-accounts-m).
3. **Set the merge rules and decide where to deploy.** Once the checks show up on the pull request, have the repository admin require them on `main`. Choose hosted staging or local Docker Compose for the exam. For hosted staging, the server operator verifies the settings and runs the deployment from `main`. See [Step 4](TODO.md#step-4-protect-the-main-branch-and-decide-where-to-deploy).
4. **Test the instructions and save the evidence.** Finish the README and API contract. Ask someone who has a clean checkout to follow the README and run the exam demo. Share the commit, passing Actions links, and demo evidence with the team. See [Step 5](TODO.md#step-5-finish-the-docs-and-rehearse-the-exam) and the [final demo checklist](TODO.md#final-demo-and-evidence).

## Who can help with each part

The original owners can review their area or point to existing evidence. The release owner coordinates the remaining work.

| Original owner | Area | Where to look for the work |
| --- | --- | --- |
| Member 1 | CI jobs, merge rules, and staging (T1, T4, T5, T6, T7) | Reports, Ruff, security scans, and the staging fix are on `feat/ci-cd-pipeline`. Repository settings and staging still need verification. |
| Member 2 | Web tests and API health (T2, T3, T17) | The web workflow, encryption tests, and readiness check are on `feat/tests-health`. |
| Member 3 | Login, key lookup, and Traefik (T12, T13, T14, T15) | Existing changes are included in `feat/ci-cd-pipeline`. Issuer and key lookup need follow-up, and the realm settings still need to be finished. |
| Member 4 | Startup, environment settings, and timeouts (T8, T9, T10, T11) | Ecaterina's changes are on `main` through [PR #35](https://github.com/owhowh0/secretshare/pull/35). Recheck them after merging. |
| Member 5 | Logs and documentation (T16, T18, T19, T20) | Logs, README, and API contract are on `feat/tests-health`. The security docs are on `main` through [PR #33](https://github.com/owhowh0/secretshare/pull/33). |

## What each presenter should be ready to show

| Topic | Demo or explanation |
| --- | --- |
| App and deployment | Start from the README and demo sign-in, send, and one-time reveal. Explain how the web app, API, proxy, login service, and datastores work together. |
| CI and tests | Open the workflow files and explain what each job checks. Show a passing run, a failed test run, and a downloadable report. Explain how the merge rules catch regressions before release. |
| Security | Explain how the app checks login tokens and lets only the intended recipient reveal a secret. Show one improvement, the risk it addresses, and the evidence that it works. |
| Health and logs | Show both health endpoints and match an `X-Request-ID` response header to the API logs. Explain the timeout behavior and one limitation of the current implementation. |

Use the same tested commit for the release demo and its passing CI links.
