#!/usr/bin/env bash
# Creates or updates a user in Keycloak via the Admin REST API.
# By default, newly created users inherit the realm's default required actions
# (CONFIGURE_TOTP for 2FA). Pass --no-otp for automated non-interactive CI users.
set -euo pipefail

NO_OTP=false
if [ "${1:-}" = "--no-otp" ]; then
  NO_OTP=true
  shift
fi

KEYCLOAK_URL="${KEYCLOAK_URL:-http://127.0.0.1:${TRAEFIK_WEB_PORT:-80}/keycloak}"
KEYCLOAK_URL="${KEYCLOAK_URL%/}"
KEYCLOAK_REALM="${KEYCLOAK_REALM:-secretshare}"
KEYCLOAK_ADMIN="${KEYCLOAK_ADMIN:-admin}"
KEYCLOAK_ADMIN_PASSWORD="${KEYCLOAK_ADMIN_PASSWORD:?KEYCLOAK_ADMIN_PASSWORD must be set}"
TARGET_USERNAME="${1:-${TEST_USER_USERNAME:-testuser}}"
TARGET_PASSWORD="${2:-${TEST_USER_PASSWORD:?TEST_USER_PASSWORD must be set}}"
TARGET_EMAIL="${3:-${TEST_USER_EMAIL:-test@example.com}}"

python3 - "${KEYCLOAK_URL}" "${KEYCLOAK_REALM}" "${KEYCLOAK_ADMIN}" "${KEYCLOAK_ADMIN_PASSWORD}" \
  "${TARGET_USERNAME}" "${TARGET_PASSWORD}" "${TARGET_EMAIL}" "${NO_OTP}" <<'PY'
import json
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

(
    kc_url,
    realm,
    admin_user,
    admin_pass,
    username,
    password,
    email,
    no_otp_str,
) = sys.argv[1:]
no_otp = no_otp_str.lower() == "true"

ctx = ssl.create_default_context()
# Allow self-signed/local TLS only when explicitly requested for preview tests
if kc_url.startswith("https://") and (
    "localhost" in kc_url or "127.0.0.1" in kc_url or ".ts.net" in kc_url
):
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE


def request(method: str, path: str, data=None, headers=None):
    hdrs = dict(headers or {})
    body = None
    if isinstance(data, dict):
        body = json.dumps(data).encode()
        hdrs.setdefault("Content-Type", "application/json")
    elif isinstance(data, str):
        body = data.encode()
    req = urllib.request.Request(f"{kc_url}{path}", data=body, headers=hdrs, method=method)
    with urllib.request.urlopen(req, context=ctx, timeout=15) as resp:
        raw = resp.read().decode()
        return resp.status, json.loads(raw) if raw else None


token_body = urllib.parse.urlencode(
    {
        "client_id": "admin-cli",
        "grant_type": "password",
        "username": admin_user,
        "password": admin_pass,
    }
)
_, token_data = request(
    "POST",
    "/realms/master/protocol/openid-connect/token",
    data=token_body,
    headers={"Content-Type": "application/x-www-form-urlencoded"},
)
auth = {"Authorization": f"Bearer {token_data['access_token']}"}

_, users = request(
    "GET",
    f"/admin/realms/{realm}/users?username={urllib.parse.quote(username)}&exact=true",
    headers=auth,
)

if not users:
    user_payload = {
        "username": username,
        "enabled": True,
        "email": email,
        "firstName": username,
        "lastName": "User",
        "emailVerified": True,
    }
    if no_otp:
        user_payload["requiredActions"] = []
    request("POST", f"/admin/realms/{realm}/users", data=user_payload, headers=auth)
    _, users = request(
        "GET",
        f"/admin/realms/{realm}/users?username={urllib.parse.quote(username)}&exact=true",
        headers=auth,
    )

user_id = users[0]["id"]
if no_otp and users[0].get("requiredActions"):
    request(
        "PUT",
        f"/admin/realms/{realm}/users/{user_id}",
        data={"requiredActions": []},
        headers=auth,
    )

request(
    "PUT",
    f"/admin/realms/{realm}/users/{user_id}/reset-password",
    data={"type": "password", "value": password, "temporary": False},
    headers=auth,
)
print(f"Provisioned Keycloak user '{username}' in realm '{realm}' (no_otp={no_otp}).")
PY
