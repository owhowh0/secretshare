#!/usr/bin/env bash
set -euo pipefail

# Runs the full post-deploy E2E smoke suite against a running SecretShare stack.
# Usage:
#   run_smoke_suite.sh <base_url> [expect_docs=false] [token_tmp_file=.token_tmp]

BASE_URL="${1:?base_url required}"
EXPECT_DOCS="${2:-false}"
TOKEN_FILE="${3:-.token_tmp}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

trap 'rm -f "${TOKEN_FILE}"' EXIT

export KEYCLOAK_TOKEN_CLIENT_ID="${KEYCLOAK_TOKEN_CLIENT_ID:-secretshare-test}"

bash "${SCRIPT_DIR}/test_web_routing.sh" "${BASE_URL}" false </dev/null
bash "${SCRIPT_DIR}/test_api_docs.sh" "${BASE_URL}" "${EXPECT_DOCS}" </dev/null
bash "${SCRIPT_DIR}/test_auth_keycloak.sh" "${BASE_URL}" "${TOKEN_FILE}" </dev/null
bash "${SCRIPT_DIR}/test_secret_lifecycle.sh" "${BASE_URL}" "${TOKEN_FILE}" </dev/null
