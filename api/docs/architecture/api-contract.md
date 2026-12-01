# API Contract

Paths below are relative to the FastAPI app. Use `/api` in front of them when calling through Traefik. Interactive documentation and the generated schema are available at `/api/docs` and `/api/openapi.json` in the local stack.

Responses include a server-generated `X-Request-ID` for log correlation. Routes marked Bearer require a Keycloak access token in `Authorization: Bearer <token>`.

| Method and path | Authentication | Request | Success response | Route errors | Rate limit |
| --- | --- | --- | --- | --- | --- |
| `GET /` | Public | None | `200` with `message` | None | None |
| `GET /health` | Public | None | `200` with `status: ok` | None | None |
| `GET /health/ready` | Public | None | `200` with `status: ready` and `dependencies.redis` and `dependencies.postgres` set to `ok` | `503` with `status: not_ready` and the failing dependencies marked `unavailable` | None |
| `GET /me` | Bearer | None | `200` with the decoded token claims | `401`, `403`, `503` | None |
| `POST /keys/register` | Bearer | `public_key`, optional `platform` and `label` | `201` with the registered device key and its metadata | `400`, `401`, `403`, `413`, `422`, `503` | None |
| `GET /keys/{user_id}` | Public | Recipient ID in the path | `200` with `user_id` and `keys`, an array of active device keys | `404`, `422`, `503` | None |
| `POST /secrets` | Public | `recipient_id`, `encrypted_keys`, `iv`, `ciphertext`, optional `ttl_seconds` | `201` with `payload_id`, `ttl_seconds`, and `expires_at` | `413`, `422`, `429`, `503` | 10 per IP per 60 seconds by default |
| `POST /secrets/exists` | Public | `payload_id` | `200` with `exists`, a boolean | `413`, `422`, `429`, `503` | Shares the reveal limit |
| `POST /secrets/reveal` | Bearer and intended recipient | `payload_id` | `200` with `recipient_id`, `encrypted_keys`, `iv`, and `ciphertext`. A successful request consumes the secret. | `400`, `401`, `403`, `404`, `413`, `422`, `429`, `503` | 30 per IP per 60 seconds total across reveal and exists by default |

## Request and Response Fields

- A device key has `device_id` (UUID), `platform`, `public_key` (SPKI PEM), `label`, and `created_at`. Registration defaults to the `web` platform. It also accepts `slack`, `teams`, and `keycloak`.
- Each `encrypted_keys` entry contains the recipient device's `device_id`, `platform`, and the RSA-OAEP-wrapped `encrypted_aes_key`. The client sends the AES-GCM ciphertext and IV as base64 strings.
- Unread secrets expire after `ttl_seconds`. The default is 600 seconds and the default allowed range is 300 to 86,400 seconds. The default ciphertext limit is 65,536 UTF-8 bytes.

## Errors

- Unexpected errors return `500` with a generic `detail`. Invalid input returns `422` with validation details that omit the rejected values. The request-body size guard returns `413`.
- Authentication returns `401` for invalid bearer tokens and `403` for missing bearer credentials. Key registration and reveal return `400` when a token lacks a usable user identifier. A reveal by a different recipient returns `403` and leaves the secret available for its intended recipient.
- A missing, expired, or consumed secret returns the same `404` on reveal. An existence check returns `200` with `exists: false` for the same states.
- Rate-limit responses (`429`) and secret-store outage responses (`503`) include `Retry-After` in seconds. The limits and window are set by `CREATE_RATE_LIMIT`, `RETRIEVE_RATE_LIMIT`, and `RATE_LIMIT_WINDOW_SECONDS`.
