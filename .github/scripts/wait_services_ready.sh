#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${1:-http://127.0.0.1}"
COMPOSE_PROJECT="${2:-}"
COMPOSE_FILES_CSV="${3:-docker-compose.yml}"
MAX_ATTEMPTS="${4:-30}"

echo "=== Waiting for services to become ready at ${BASE_URL} ==="
ATTEMPTS=0
READY=0
while [ $ATTEMPTS -lt $MAX_ATTEMPTS ]; do
  ATTEMPTS=$((ATTEMPTS + 1))
  WEB_CODE=$(curl -s -k -o /dev/null -w "%{http_code}" -m 5 "${BASE_URL}/" || echo "CURL_ERR_$?")
  API_CODE=$(curl -s -k -o /dev/null -w "%{http_code}" -m 5 "${BASE_URL}/api/health/ready" || echo "CURL_ERR_$?")
  KC_TARGET="${KEYCLOAK_URL:-${BASE_URL}/keycloak}"
  KC_CODE=$(curl -s -k -o /dev/null -w "%{http_code}" -m 5 "${KC_TARGET%/}/realms/secretshare" || echo "CURL_ERR_$?")
  echo "[$(date +'%T')] [Attempt ${ATTEMPTS}/${MAX_ATTEMPTS}] Web: ${WEB_CODE} | API: ${API_CODE} | Keycloak: ${KC_CODE}"
  if [ "${WEB_CODE}" = "200" ] && [ "${API_CODE}" = "200" ] && [ "${KC_CODE}" = "200" ]; then
    echo "=== All services responded with 200 OK! ==="
    READY=1
    break
  fi
  sleep 2
done

if [ "$READY" -ne 1 ]; then
  echo "=== Readiness verification timed out after ${MAX_ATTEMPTS} attempts! ==="
  echo "=== Diagnostic curl to Web: ==="
  curl -v -L -m 10 "${BASE_URL}/" || true
  echo "=== Diagnostic curl to API: ==="
  curl -v -m 10 "${BASE_URL}/api/health/ready" || true
  echo "=== Diagnostic curl to Keycloak: ==="
  curl -v -m 10 "${BASE_URL}/keycloak/realms/secretshare" || true
  if [ -n "${COMPOSE_PROJECT}" ]; then
    COMPOSE_ARGS=(-p "${COMPOSE_PROJECT}")
    IFS=',' read -ra FILES <<< "${COMPOSE_FILES_CSV}"
    for f in "${FILES[@]}"; do
      COMPOSE_ARGS+=(-f "${f}")
    done
    echo "=== Container Status: ==="
    docker compose "${COMPOSE_ARGS[@]}" ps -a || true
    echo "=== WEB CONTAINER LOGS (last 100 lines): ==="
    docker compose "${COMPOSE_ARGS[@]}" logs --tail 100 web || true
    echo "=== API CONTAINER LOGS (last 100 lines): ==="
    docker compose "${COMPOSE_ARGS[@]}" logs --tail 100 api || true
    echo "=== KEYCLOAK CONTAINER LOGS (last 50 lines): ==="
    docker compose "${COMPOSE_ARGS[@]}" logs --tail 50 keycloak || true
    echo "=== TAILSCALE CONTAINER LOGS (last 50 lines): ==="
    docker compose "${COMPOSE_ARGS[@]}" logs --tail 50 tailscale || true
  fi
  exit 1
fi
