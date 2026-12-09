# Roadmap, Constraints & Known Issues

## 1. Design constraints

- Keep plaintext and unwrapped encryption keys in the browser. The API validates the envelope's structure, size, TTL, and recipient metadata.
- Preserve the atomic recipient check and deletion in Redis. Keep the same reveal response for unknown, expired, and consumed IDs.
- Carry secret IDs in the body of API lookups and keep full IDs, ciphertext, and credentials out of logs.
- Configure the Python API through `Settings`. Keep the web deployment on a single browser-facing origin with a separate hostname per preview.

[Security invariants](06_secret_lifecycle_and_e2e_encryption.md#4-security-invariants) · [Repository guide](../AGENTS.md)

## 2. Changes already on main

| Work | Result |
| --- | --- |
| PRs #19–#21 | Typed settings, configurable TTL, byte-based validation, sanitized HTTP errors, and migrations before API startup. |
| PRs #22–#23 and #31 | Hybrid browser encryption, a public device-key registry, datastore TLS, and share links with a burn confirmation. |
| PRs #26–#29 | Recipient-checked atomic reveal, body-based existence checks, preview completion checks, and per-client rate limiting and audit IPs. |
| Exam release and security changes | API readiness and request logging, crypto tests, verified token issuer, authentication for public-key lookup, provisioned demo users, and Swagger disabled in production. |
| PRs #38–#40 and #43 | Next.js as the API and Keycloak proxy, Tailscale directly to Next.js in preview, reorganized CI and deployment, a preview Compose overlay, and an updated README. |

## 3. Known limitations and follow-up

| Area | Current state |
| --- | --- |
| Reveal before decryption | Redis consumes the envelope before the browser decrypts it. A fresh browser profile without a matching private key can exhaust the one allowed delivery. The browser can also lose the response after deletion. |
| Browser key storage | Device keys are extractable and stored in IndexedDB. The design trusts the browser environment, the delivered JavaScript, and the public keys returned by the API. |
| Public-key directory | Lookup requires a valid token. An authenticated caller can still distinguish available keys from a missing recipient or a recipient without active keys. |
| Datastore TLS | The API checks the CA chain for PostgreSQL and Redis with hostname verification disabled. |
| Delivery and audit | The rate limiter can allow requests during a Redis error, although secret operations still depend on Redis. A failed audit write can leave an event unrecorded. |
| Hosted preview | The recorded PR #43 deployment failed during Keycloak's database migration with `No space left on device`. Use a later successful verify job as evidence after addressing storage on the staging host. |

[Troubleshooting](03_troubleshooting_and_edge_cases.md) · [Security notes](../README.md#security-notes) · [Risk register](../api/docs/security/risk-register.md)

## 4. Feature ideas

- Check that the receiving device is covered by the envelope before burning it. Any device-aware reveal design must preserve the atomic recipient and state checks.
- Store private keys as non-extractable browser keys.
- Consider a sender view for active secrets or early deletion. The existing envelope is addressed to a recipient and carries no creator field for a sender's listing.
- Add interactive passkey enrollment or integrations for other messaging platforms if they become project goals.
