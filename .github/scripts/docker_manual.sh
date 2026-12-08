#!/usr/bin/env bash
set -euo pipefail

# Generates docker-compose.home.yml override, launches the persistent manual
# deployment stack on 127.0.0.1:3000, and syncs the Keycloak redirect URI.
#
# Usage:
#   docker_manual.sh up <repo_dir> <project> <public_url> [keycloak_realm]

CMD="${1:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

case "${CMD}" in
  up)
    REPO_DIR="${2:?repo_dir required}"
    PROJECT="${3:?project required}"
    PUBLIC_URL="${4:?public_url required}"
    KC_REALM="${5:-secretshare}"

    cd "${REPO_DIR}"

    printf '%s\n' \
      'services:' \
      '  web:' \
      '    ports: !override' \
      '      - "127.0.0.1:3000:3000"' \
      '    environment:' \
      "      AUTH_URL: ${PUBLIC_URL}/api/auth" \
      "      KEYCLOAK_ISSUER: ${PUBLIC_URL}/keycloak/realms/${KC_REALM}" \
      '' \
      '  api:' \
      '    environment:' \
      "      KEYCLOAK_ISSUER: ${PUBLIC_URL}/keycloak/realms/${KC_REALM}" \
      "      ALLOWED_ORIGINS: '[\"${PUBLIC_URL}\"]'" \
      '' \
      '  keycloak:' \
      '    environment:' \
      "      KC_HOSTNAME: ${PUBLIC_URL}/keycloak" \
      "      KC_HOSTNAME_ADMIN: ${PUBLIC_URL}/keycloak" \
      > "${REPO_DIR}/docker-compose.home.yml"

    echo "=== Deploying persistent ${PROJECT} stack on 127.0.0.1:3000 ==="
    docker compose -p "${PROJECT}" -f docker-compose.yml -f docker-compose.home.yml up -d --build --wait --remove-orphans </dev/null

    PG_USER=$(grep '^POSTGRES_USER=' .env | cut -d= -f2- || echo "secretshare")
    KC_DB=$(grep '^KEYCLOAK_DB=' .env | cut -d= -f2- || echo "keycloak")
    bash "${SCRIPT_DIR}/sync_keycloak_redirect.sh" \
      "${PROJECT}" "docker-compose.yml,docker-compose.home.yml" "${PG_USER}" "${KC_DB}" \
      "${PUBLIC_URL}/api/auth/callback/keycloak"
    ;;

  *)
    echo "Usage: $0 up <repo_dir> <project> <public_url> [keycloak_realm]" >&2
    exit 1
    ;;
esac
