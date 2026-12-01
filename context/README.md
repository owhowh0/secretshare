# SecretShare project context

Start with the document for the task at hand.

| Task | Document |
| --- | --- |
| Find code and pick a check | [Repository guide](../AGENTS.md) |
| Set up, run, or test the project | [README](../README.md) |
| Check API routes, payloads, and response codes | [API contract](../api/docs/architecture/api-contract.md) |
| Find current release tasks and owners | [Release checklist](../TODO.md) and [team handoff](../TEAM_SPLIT.md) |

## Design and troubleshooting notes

Use these notes for design decisions and past fixes. Check the code and workflows on your branch for current behavior.

| Area | Document |
| --- | --- |
| Compose, Traefik, internal TLS, and settings | [Architecture and routing](01_architecture_and_routing.md) |
| Login, tokens, and the Keycloak realm | [Authentication and Keycloak](02_authentication_and_keycloak.md) |
| Known failure modes and fixes | [Troubleshooting and edge cases](03_troubleshooting_and_edge_cases.md) |
| CI, preview smoke checks, and staging | [CI/CD and deployment](04_ci_cd_and_deployment.md) |
| Earlier decisions and feature ideas | [Roadmap](05_roadmap_and_next_steps.md) |
| Encryption, device keys, and one-time reveal | [Secret lifecycle and invariants](06_secret_lifecycle_and_e2e_encryption.md) |
| Tests, pull requests, and Windows development | [Working conventions](07_working_conventions.md) |
