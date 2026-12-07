#!/usr/bin/env bash
set -euo pipefail

# Manages the Docker Compose stack lifecycle for CI integration jobs.
# Usage:
#   docker_stack.sh ci-env   # Writes throwaway .env and exports KC_PWD / TEST_USER_PWD to GITHUB_ENV
#   docker_stack.sh up [...] # Starts db, keycloak, web, and api and waits for health (accepts extra flags like --no-build)
#   docker_stack.sh logs     # Prints logs for all stack services
#   docker_stack.sh down     # Tears down containers and volumes

CMD="${1:-}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"
COMPOSE_PROJECT="${COMPOSE_PROJECT:-secretshare}"

case "${CMD}" in
  ci-env)
    POSTGRES_PWD=$(openssl rand -hex 16)
    KC_PWD=$(openssl rand -hex 16)
    AUTH_SEC=$(openssl rand -hex 32)
    TEST_USER_PWD=$(openssl rand -hex 24)

    if [ -n "${GITHUB_ENV:-}" ]; then
      echo "KC_PWD=${KC_PWD}" >> "${GITHUB_ENV}"
      echo "TEST_USER_PWD=${TEST_USER_PWD}" >> "${GITHUB_ENV}"
    fi

    cat <<EOF > .env
POSTGRES_USER=secretshare
POSTGRES_PASSWORD=${POSTGRES_PWD}
POSTGRES_DB=secretshare
KEYCLOAK_ADMIN=admin
KEYCLOAK_ADMIN_PASSWORD=${KC_PWD}
AUTH_SECRET=${AUTH_SEC}
KEYCLOAK_DB=keycloak
KEYCLOAK_REALM=secretshare
KEYCLOAK_CLIENT_ID=secretshare-api
TEST_USER_PASSWORD=${TEST_USER_PWD}
EOF
    ;;

  up)
    shift
    docker compose -p "${COMPOSE_PROJECT}" -f "${COMPOSE_FILE}" up -d --wait "$@" db keycloak web api
    ;;

  logs)
    docker compose -p "${COMPOSE_PROJECT}" -f "${COMPOSE_FILE}" logs keycloak db api web
    ;;

  down)
    docker compose -p "${COMPOSE_PROJECT}" -f "${COMPOSE_FILE}" down -v --remove-orphans
    ;;

  *)
    echo "Usage: $0 {ci-env|up|logs|down}" >&2
    exit 1
    ;;
esac
