#!/usr/bin/env bash
set -euo pipefail

# Generates docker-compose.home.yml override, launches the persistent manual
# deployment stack on 127.0.0.1, and syncs the Keycloak redirect URI.
#
# Usage:
#   docker_manual.sh up <repo_dir> <project> <web_port> <kc_port> <public_url> [keycloak_realm]

CMD="${1:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

case "${CMD}" in
  up)
    REPO_DIR="${2:?repo_dir required}"
    PROJECT="${3:?project required}"
    WEB_PORT="${4:?web_port required}"
    KC_PORT="${5:?kc_port required}"
    PUBLIC_URL="${6:?public_url required}"
    KC_REALM="${7:-secretshare}"

    cd "${REPO_DIR}"

    printf '%s\n' \
      'services:' \
      '  web:' \
      '    environment:' \
      '      - INTERNAL_API_URL=http://api:8000' \
      '      - INTERNAL_KEYCLOAK_URL=http://keycloak:8080' \
      "      - AUTH_URL=${PUBLIC_URL}/api/auth" \
      "      - AUTH_KEYCLOAK_ISSUER=${PUBLIC_URL}/keycloak/realms/${KC_REALM}" \
      "      - KEYCLOAK_ISSUER=${PUBLIC_URL}/keycloak/realms/${KC_REALM}" \
      '' \
      '  api:' \
      '    environment:' \
      "      - KEYCLOAK_ISSUER=${PUBLIC_URL}/keycloak/realms/${KC_REALM}" \
      "      - ALLOWED_ORIGINS=[\"${PUBLIC_URL}\"]" \
      '' \
      '  keycloak:' \
      '    ports:' \
      "      - \"127.0.0.1:${KC_PORT}:8080\"" \
      '    environment:' \
      '      - KC_PROXY_HEADERS=xforwarded' \
      '      - KC_HOSTNAME_STRICT=false' \
      '      - KC_HOSTNAME_BACKCHANNEL_DYNAMIC=true' \
      "      - KC_HOSTNAME=${PUBLIC_URL}/keycloak" \
      "      - KC_HOSTNAME_ADMIN=${PUBLIC_URL}/keycloak" \
      > "${REPO_DIR}/docker-compose.home.yml"

    echo "=== Deploying persistent ${PROJECT} stack (no Traefik) on 127.0.0.1:${WEB_PORT} (web) & :${KC_PORT} (keycloak) ==="
    WEB_BIND_ADDRESS=127.0.0.1 docker compose -p "${PROJECT}" -f docker-compose.yml -f docker-compose.home.yml up -d --build --wait --remove-orphans </dev/null

    PG_USER=$(grep '^POSTGRES_USER=' .env | cut -d= -f2- || echo "secretshare")
    KC_DB=$(grep '^KEYCLOAK_DB=' .env | cut -d= -f2- || echo "keycloak")
    bash "${SCRIPT_DIR}/sync_keycloak_redirect.sh" \
      "${PROJECT}" "docker-compose.yml,docker-compose.home.yml" "${PG_USER}" "${KC_DB}" \
      "${PUBLIC_URL}/api/auth/callback/keycloak"
    ;;

  *)
    echo "Usage: $0 up <repo_dir> <project> <web_port> <kc_port> <public_url> [keycloak_realm]" >&2
    exit 1
    ;;
esac
