#!/usr/bin/env bash
set -euo pipefail

# Idempotently ensures the exact OAuth callback URI is registered in Keycloak's
# Postgres database (needed when a persisted DB skips realm import) and removes
# any legacy wildcard '*' redirect URI.
#
# Usage:
#   sync_keycloak_redirect.sh <compose_project> <compose_files_csv> <pg_user> <kc_db> <callback_url>
# Example:
#   sync_keycloak_redirect.sh "pr-42" "docker-compose.preview.yml" "secretshare" "keycloak_pr_42" "https://pr-42.ts.net/api/auth/callback/keycloak"

PROJECT="${1:?compose project name required}"
COMPOSE_FILES_CSV="${2:?compose file(s) required (comma-separated)}"
PG_USER="${3:?postgres user required}"
KC_DB="${4:?keycloak db name required}"
CALLBACK_URL="${5:?callback url required}"

COMPOSE_ARGS=(-p "${PROJECT}")
IFS=',' read -ra FILES <<< "${COMPOSE_FILES_CSV}"
for f in "${FILES[@]}"; do
  COMPOSE_ARGS+=(-f "${f}")
done

docker compose "${COMPOSE_ARGS[@]}" exec -T </dev/null db \
  psql -U "${PG_USER}" -d "${KC_DB}" -c \
  "INSERT INTO redirect_uris (client_id, value) SELECT id, '${CALLBACK_URL}' FROM client WHERE client_id='secretshare-api' AND NOT EXISTS (SELECT 1 FROM redirect_uris WHERE client_id=client.id AND value='${CALLBACK_URL}');" 2>/dev/null || true

docker compose "${COMPOSE_ARGS[@]}" exec -T </dev/null db \
  psql -U "${PG_USER}" -d "${KC_DB}" -c \
  "DELETE FROM redirect_uris WHERE client_id IN (SELECT id FROM client WHERE client_id='secretshare-api') AND value='*';" 2>/dev/null || true
