#!/usr/bin/env bash
# Provision Keycloak users via Admin REST API.
#
# Modes:
#   Interactive (prompts in CLI and creates 3 mock users):
#     bash scripts/provision-keycloak-user.sh
#   Non-interactive 3 mock users (for manual deploy / CI):
#     bash scripts/provision-keycloak-user.sh --mock-users [--output .env.mock] [--no-otp]
#   Single CI user (backwards-compatible with test scripts):
#     bash scripts/provision-keycloak-user.sh --no-otp [username [password [email]]]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

_ENV_KEYCLOAK_URL="${KEYCLOAK_URL-}"
_ENV_KEYCLOAK_REALM="${KEYCLOAK_REALM-}"
_ENV_KEYCLOAK_ADMIN="${KEYCLOAK_ADMIN-}"
_ENV_KEYCLOAK_ADMIN_PASSWORD="${KEYCLOAK_ADMIN_PASSWORD-}"
_ENV_TEST_USER_USERNAME="${TEST_USER_USERNAME-}"
_ENV_TEST_USER_PASSWORD="${TEST_USER_PASSWORD-}"
_ENV_TEST_USER_EMAIL="${TEST_USER_EMAIL-}"

if [ -f "${ROOT_DIR}/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "${ROOT_DIR}/.env"
  set +a
fi

[ -n "${_ENV_KEYCLOAK_URL}" ] && KEYCLOAK_URL="${_ENV_KEYCLOAK_URL}"
[ -n "${_ENV_KEYCLOAK_REALM}" ] && KEYCLOAK_REALM="${_ENV_KEYCLOAK_REALM}"
[ -n "${_ENV_KEYCLOAK_ADMIN}" ] && KEYCLOAK_ADMIN="${_ENV_KEYCLOAK_ADMIN}"
[ -n "${_ENV_KEYCLOAK_ADMIN_PASSWORD}" ] && KEYCLOAK_ADMIN_PASSWORD="${_ENV_KEYCLOAK_ADMIN_PASSWORD}"
[ -n "${_ENV_TEST_USER_USERNAME}" ] && TEST_USER_USERNAME="${_ENV_TEST_USER_USERNAME}"
[ -n "${_ENV_TEST_USER_PASSWORD}" ] && TEST_USER_PASSWORD="${_ENV_TEST_USER_PASSWORD}"
[ -n "${_ENV_TEST_USER_EMAIL}" ] && TEST_USER_EMAIL="${_ENV_TEST_USER_EMAIL}"

MODE="interactive"
NO_OTP=false
OUTPUT_FILE=""
POSITIONAL=()

while [ $# -gt 0 ]; do
  case "$1" in
    --mock-users)
      MODE="mock"
      shift
      ;;
    --no-otp)
      NO_OTP=true
      if [ "${MODE}" = "interactive" ]; then
        MODE="single"
      fi
      shift
      ;;
    --output)
      OUTPUT_FILE="${2:?--output requires a file path}"
      shift 2
      ;;
    -h|--help)
      sed -n '2,11p' "$0"
      exit 0
      ;;
    *)
      POSITIONAL+=("$1")
      shift
      ;;
  esac
done

if [ "${MODE}" = "interactive" ] && [ "${#POSITIONAL[@]}" -gt 0 ]; then
  MODE="single"
fi

DEFAULT_KC_PORT="${KEYCLOAK_HOST_PORT:-${TRAEFIK_WEB_PORT:-80}}"
if [ -n "${_ENV_KEYCLOAK_URL}" ]; then
  KC_URL_DEFAULT="${_ENV_KEYCLOAK_URL}"
elif [ -n "${PR_HOSTNAME:-}" ]; then
  KC_URL_DEFAULT="https://${PR_HOSTNAME}/keycloak"
else
  KC_URL_DEFAULT="${KEYCLOAK_URL:-http://127.0.0.1:${DEFAULT_KC_PORT}/keycloak}"
  if [[ "${KC_URL_DEFAULT}" =~ ://keycloak(:[0-9]+)?(/|$) ]]; then
    KC_URL_DEFAULT="http://127.0.0.1:${DEFAULT_KC_PORT}/keycloak"
  fi
fi
KC_REALM_DEFAULT="${KEYCLOAK_REALM:-secretshare}"
KC_ADMIN_DEFAULT="${KEYCLOAK_ADMIN:-admin}"
KC_ADMIN_PASS_DEFAULT="${KEYCLOAK_ADMIN_PASSWORD:-}"

if [ "${MODE}" = "interactive" ]; then
  read -rp "Keycloak URL [${KC_URL_DEFAULT}]: " input_url
  KC_URL="${input_url:-${KC_URL_DEFAULT}}"

  read -rp "Realm [${KC_REALM_DEFAULT}]: " input_realm
  KC_REALM="${input_realm:-${KC_REALM_DEFAULT}}"

  read -rp "Admin username [${KC_ADMIN_DEFAULT}]: " input_admin
  KC_ADMIN="${input_admin:-${KC_ADMIN_DEFAULT}}"

  if [ -n "${KC_ADMIN_PASS_DEFAULT}" ]; then
    read -rsp "Admin password [use .env value]: " input_pass
    echo ""
    KC_ADMIN_PASS="${input_pass:-${KC_ADMIN_PASS_DEFAULT}}"
  else
    read -rsp "Admin password: " KC_ADMIN_PASS
    echo ""
  fi
  [ -n "${KC_ADMIN_PASS}" ] || { echo "Admin password is required." >&2; exit 1; }

  read -rp "Require 2FA (TOTP) on first login? [Y/n]: " input_otp
  case "${input_otp:-y}" in
    n|N|no|NO) NO_OTP=true ;;
    *) NO_OTP=false ;;
  esac

  read -rsp "Password for alice (alice@example.com) [Enter for random]: " MOCK_ALICE_PASSWORD
  echo ""
  read -rsp "Password for bob (bob@example.com) [Enter for random]: " MOCK_BOB_PASSWORD
  echo ""
  read -rsp "Password for carol (carol@example.com) [Enter for random]: " MOCK_CAROL_PASSWORD
  echo ""
  export MOCK_ALICE_PASSWORD MOCK_BOB_PASSWORD MOCK_CAROL_PASSWORD
else
  KC_URL="${KC_URL_DEFAULT}"
  KC_REALM="${KC_REALM_DEFAULT}"
  KC_ADMIN="${KC_ADMIN_DEFAULT}"
  KC_ADMIN_PASS="${KC_ADMIN_PASS_DEFAULT:?KEYCLOAK_ADMIN_PASSWORD must be set}"
fi

KC_URL="${KC_URL%/}"

python3 - "${MODE}" "${KC_URL}" "${KC_REALM}" "${KC_ADMIN}" "${KC_ADMIN_PASS}" "${NO_OTP}" "${OUTPUT_FILE}" "${POSITIONAL[@]+"${POSITIONAL[@]}"}" <<'PY'
import json
import os
import secrets
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

mode, kc_url, realm, admin_user, admin_pass, no_otp_str, output_file = sys.argv[1:8]
args = sys.argv[8:]
no_otp = no_otp_str.lower() == "true"

ctx = ssl.create_default_context()
if kc_url.startswith("https://") and (
    "localhost" in kc_url or "127.0.0.1" in kc_url or ".ts.net" in kc_url
):
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE


def api(method: str, path: str, data=None, headers=None):
    hdrs = dict(headers or {})
    body = None
    if isinstance(data, dict):
        body = json.dumps(data).encode()
        hdrs.setdefault("Content-Type", "application/json")
    elif isinstance(data, str):
        body = data.encode()
    req = urllib.request.Request(f"{kc_url}{path}", data=body, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=15) as resp:
            raw = resp.read().decode()
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode(errors="replace")
        print(f"Keycloak error {exc.code} on {method} {kc_url}{path}: {err_body}", file=sys.stderr)
        raise SystemExit(1) from None


token_body = urllib.parse.urlencode(
    {
        "client_id": "admin-cli",
        "grant_type": "password",
        "username": admin_user,
        "password": admin_pass,
    }
)
_, token_data = api(
    "POST",
    "/realms/master/protocol/openid-connect/token",
    data=token_body,
    headers={"Content-Type": "application/x-www-form-urlencoded"},
)
auth = {"Authorization": f"Bearer {token_data['access_token']}"}


def ensure_user(username: str, password: str, email: str, first: str, last: str) -> None:
    _, found = api(
        "GET",
        f"/admin/realms/{realm}/users?username={urllib.parse.quote(username)}&exact=true",
        headers=auth,
    )
    if not found:
        payload = {
            "username": username,
            "enabled": True,
            "email": email,
            "firstName": first,
            "lastName": last,
            "emailVerified": True,
        }
        if no_otp:
            payload["requiredActions"] = []
        api("POST", f"/admin/realms/{realm}/users", data=payload, headers=auth)
        _, found = api(
            "GET",
            f"/admin/realms/{realm}/users?username={urllib.parse.quote(username)}&exact=true",
            headers=auth,
        )

    user_id = found[0]["id"]
    if no_otp and found[0].get("requiredActions"):
        api("PUT", f"/admin/realms/{realm}/users/{user_id}", data={"requiredActions": []}, headers=auth)

    api(
        "PUT",
        f"/admin/realms/{realm}/users/{user_id}/reset-password",
        data={"type": "password", "value": password, "temporary": False},
        headers=auth,
    )


if mode == "single":
    uname = args[0] if len(args) > 0 else os.environ.get("TEST_USER_USERNAME", "testuser")
    upass = args[1] if len(args) > 1 else os.environ["TEST_USER_PASSWORD"]
    uemail = args[2] if len(args) > 2 else os.environ.get("TEST_USER_EMAIL", "test@example.com")
    ensure_user(uname, upass, uemail, uname, "User")
    print(f"Provisioned Keycloak user '{uname}' in realm '{realm}' (no_otp={no_otp}).")
    raise SystemExit(0)

# Mock 3-user mode (interactive or --mock-users)
existing_passwords = {}
if output_file and os.path.exists(output_file):
    with open(output_file, encoding="utf-8") as fh:
        for line in fh:
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1)
                existing_passwords[k] = v

specs = [
    ("alice", "alice@example.com", "Alice", "Mock", "MOCK_ALICE_PASSWORD"),
    ("bob", "bob@example.com", "Bob", "Mock", "MOCK_BOB_PASSWORD"),
    ("carol", "carol@example.com", "Carol", "Mock", "MOCK_CAROL_PASSWORD"),
]

results = []
for uname, email, first, last, env_key in specs:
    if mode == "interactive":
        pw = os.environ.get(env_key) or existing_passwords.get(env_key) or secrets.token_urlsafe(16)
    else:
        pw = existing_passwords.get(env_key) or os.environ.get(env_key) or secrets.token_urlsafe(16)
    ensure_user(uname, pw, email, first, last)
    results.append((uname, email, pw, env_key))

if output_file:
    lines = [
        f"# Mock Keycloak users for realm '{realm}' (2FA={'disabled' if no_otp else 'enabled'})",
    ]
    for uname, email, pw, env_key in results:
        lines.append(f"{env_key}={pw}")
        lines.append(f"# {uname} <{email}>")
    fd = os.open(output_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"Provisioned 3 mock users in realm '{realm}'; saved credentials to {output_file} (mode 600).")
else:
    print(f"\nProvisioned 3 mock users in realm '{realm}' (2FA={'disabled' if no_otp else 'enabled'}):")
    for uname, email, pw, _ in results:
        print(f"  {uname} ({email}) -> {pw}")
PY
