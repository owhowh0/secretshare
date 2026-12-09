# Secret Lifecycle & End-to-End Encryption

A secret is addressed to one recipient. The sender's browser encrypts the text and sends a ciphertext envelope. The server stores it temporarily and delivers it at most once to that recipient account.

## 1. Addressed hybrid encryption

| Piece | Where it lives | Notes |
| --- | --- | --- |
| RSA-OAEP 2048 key pair with SHA-256 | Browser IndexedDB (`secretshare_keystore`), scoped by username | The browser generates a pair during device onboarding if a local pair is missing. It keeps the private key locally. |
| Device public key (SPKI PEM) | PostgreSQL `device_keys` linked to `users` | The signed-in browser registers it through `POST /api/keys/register`. Registration replaces earlier active keys for the same user and platform by marking them revoked. |
| Per-secret AES-256-GCM key | Browser memory during encryption or decryption | The sender wraps a copy of the key with RSA-OAEP for each active recipient key. The wrapped copies form `encrypted_keys`. |
| Envelope with `recipient_id`, `encrypted_keys`, `iv`, and `ciphertext` | Redis `s:<payload_id>` as JSON | Stored with an expiry and deleted atomically on a successful reveal. |
| Audit events | PostgreSQL `audit_events` | Records event metadata and an eight-character ID prefix. |

[Web Crypto helpers](../web/lib/crypto.ts) · [IndexedDB](../web/lib/key-store.ts) · [Device-key service](../api/app/services/keys.py)

### Create

1. The sender's browser uses its access token to look up the recipient's active public keys at `GET /api/keys/{user_id}`. With no active keys the lookup returns `404`.
2. The browser generates a fresh AES key and random 12-byte IV, and encrypts the plaintext with AES-GCM. It wraps the AES key with each returned device public key.
3. The browser submits the envelope to `POST /api/secrets` with an optional `ttl_seconds`. Redis sets the TTL on write. The default is 600 seconds with a default allowed range of 300 to 86,400 seconds.
4. The response gives `payload_id`, `ttl_seconds`, and `expires_at`. The UI creates a copyable `/?id=<payload_id>` link.

### Reveal

1. Opening the link or entering an ID manually triggers `POST /api/secrets/exists` with the ID in JSON. That check only reads existence. The older `/s/<id>` and `/secret/<id>` pages redirect to the share page.
2. The interface shows a burn warning before the recipient confirms. Reveal requires the recipient's access token.
3. On **Reveal & Burn**, the browser sends the ID to `POST /api/secrets/reveal`. The API identifies the caller and gets the encrypted envelope from Redis in the same operation that deletes it.
4. The browser tries the wrapped keys with its local private key. If it unwraps a matching AES key, it decrypts and checks the AES-GCM ciphertext locally.

[Frontend flow](../web/app/page.tsx) · [Secret API routes](../api/app/api/routes/secrets.py)

## 2. API reference

`POST /api/secrets` and `POST /api/secrets/exists` are public. The web sender needs a valid session for the authenticated public-key lookup. The recipient needs a valid token and a matching identity to reveal. The public share URL contains the lookup ID. The reveal and existence **API** URLs use fixed paths and carry the ID in the request body. [API contract](../api/docs/architecture/api-contract.md) · [Authentication](02_authentication_and_keycloak.md#4-api-token-verification)

## 3. The atomic, recipient-checked burn

`SecretStore.burn_for_recipient` runs a Lua script inside Redis. It reads the envelope, decodes it, checks the recipient, and deletes the record on a match. Redis executes this as one operation, so a second reveal cannot read the record between the check and deletion.

| Redis result | API behavior |
| --- | --- |
| `missing` | `404` for an unknown, expired, or already consumed envelope. |
| `denied` | `403`. The record and its TTL are preserved if the recipient differs or the stored envelope is malformed. |
| `burned` | `200` with the envelope. The Redis record has been deleted. |

In the old flow, `GETDEL` deleted the record before Python checked the caller. Moving to separate `GET` and `DEL` commands would allow two requests to read the same record first. The current check takes the verified token's `preferred_username` (or `sub`) and compares it with the stored `recipient_id` inside the atomic operation. Real-Redis tests cover a single winner among concurrent requests and a wrong-recipient denial followed by a successful reveal. [Redis store](../api/app/storage/redis_store.py) · [Invariant tests](../api/tests/security/test_secrets_invariants.py)

## 4. Security Invariants

The code refers to these numbered properties. See the [security requirements](../api/docs/security/security-requirements.md) for project controls.

| # | Invariant | Implementation and limits |
| --- | --- | --- |
| 1 | Keep plaintext and the unwrapped AES key in the browser. | The API validates the input schema, ciphertext size, TTL, and recipient metadata. The server receives the encrypted message and wrapped keys. |
| 2 | Keep device private keys in the browser as non-exportable keys. | The current Web Crypto key generation is extractable. IndexedDB stores the private key locally, and the registration request carries the public key. |
| 3 | Deliver each envelope at most once, to its intended recipient. | The Redis script combines recipient verification and deletion. |
| 4 | Generate unpredictable IDs. | `secrets.token_urlsafe(32)` uses 32 random bytes to produce a 43-character URL-safe ID. |
| 5 | Give the same reveal response for unknown, expired, and consumed IDs. | One `404` mapping. Tests compare the status, body, and stable headers, with separate assertions for generated request IDs. |
| 6 | Keep full payload IDs, ciphertext, and tokens out of API logs. | Reveal and existence checks carry the ID in JSON (AUD-6). Uvicorn's filter scrubs legacy ID-bearing paths and strips query strings from access logs. The audit record uses the ID prefix. |

The ciphertext cap is 65,536 UTF-8 bytes by default. A separate body limit bounds the full request. Validation errors retain field locations and reasons and omit rejected input values. `X-Request-ID` is an independent identifier for tracing HTTP requests. [Size limit](../api/app/core/limits.py) · [Validation errors](../api/app/api/errors.py) · [Access-log tests](../api/tests/security/test_access_log.py)

## 5. Practical limits of one-time delivery

- Use a browser profile whose private key matches a key used when the secret was sent. A successful reveal consumes the record before the browser decrypts it. That bounds delivery to one response even if the connection drops or client decryption fails.
- The API sees the envelope and routing metadata, including the recipient and TTL. The browser and the public-key directory are part of the trust model.
- Holders of a share link can check availability. On reveal, `403` for a different authenticated recipient is distinct from `404` for a missing record. The indistinguishability property covers the different reasons a record is missing.
