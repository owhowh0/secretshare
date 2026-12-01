# SecretShare

SecretShare relays browser-encrypted secrets to an intended recipient for a one-time reveal.

## Where to work

| Area | Start here |
| --- | --- |
| API startup and health | [`api/app/main.py`](api/app/main.py), [`api/tests/test_api.py`](api/tests/test_api.py) |
| API settings | [`api/app/core/config.py`](api/app/core/config.py), [`api/tests/test_config.py`](api/tests/test_config.py) |
| Secret and device-key endpoints | [`api/app/api/routes/`](api/app/api/routes/), [`api/app/services/`](api/app/services/), [API contract](api/docs/architecture/api-contract.md) |
| Web UI and encryption | [`web/app/`](web/app/), [`web/lib/crypto.ts`](web/lib/crypto.ts), [`web/tests/unit/crypto.test.mjs`](web/tests/unit/crypto.test.mjs) |
| Login, routing, and deployment | [`api/app/core/auth.py`](api/app/core/auth.py), [`web/auth.ts`](web/auth.ts), [deployment notes](context/04_ci_cd_and_deployment.md) |

Use the [context index](context/README.md) to find design and troubleshooting notes for the area you are changing.

## Rules for changes

- Keep plaintext in the browser. Preserve the recipient check and atomic deletion on reveal. Keep full payload IDs, tokens, and secret values out of logs. See the [security invariants](context/06_secret_lifecycle_and_e2e_encryption.md#4-security-invariants).
- Add API configuration through `Settings`. Use the existing test helpers in [`api/tests/fakes.py`](api/tests/fakes.py).
- When the API contract changes, update the contract, affected tests, web callers, and [preview smoke scripts](.github/scripts/) together.

## Verify your change

Run the focused test first, then the relevant quick check from the repo root.

```text
python scripts/check.py api
python scripts/check.py web
```

Find prerequisites and full-suite commands in [Running Automated Tests](README.md#running-automated-tests). Report which checks ran, which skipped, and why. Use the [release checklist](TODO.md) for final CI and deployment evidence.
