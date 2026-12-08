#!/usr/bin/env bash
set -euo pipefail

# Manages the isolated Docker Compose preview stack and Tailscale sidecar.
# Usage:
#   docker_preview.sh up <worktree_dir> <pr_num> <pr_hostname>
#   docker_preview.sh down <repo_dir> <pr_num>

CMD="${1:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

case "${CMD}" in
  up)
    WORKTREE_DIR="${2:?worktree_dir required}"
    PR_NUM="${3:?pr_num required}"
    PR_HOSTNAME="${4:?pr_hostname required}"
    PROJECT="pr-${PR_NUM}"
    BASE_FILE="${WORKTREE_DIR}/docker-compose.yml"
    PREVIEW_FILE="${WORKTREE_DIR}/docker-compose.preview.yml"
    COMPOSE_ARGS=(-p "${PROJECT}" -f "${BASE_FILE}" -f "${PREVIEW_FILE}")

    cd "${WORKTREE_DIR}"

    echo "=== Building & launching isolated stack ==="
    if ! docker compose "${COMPOSE_ARGS[@]}" up -d --build --remove-orphans </dev/null; then
      echo "=== Initial compose up failed, resetting stale volumes and retrying... ==="
      docker compose "${COMPOSE_ARGS[@]}" down -v --remove-orphans </dev/null || true
      docker compose "${COMPOSE_ARGS[@]}" up -d --build --remove-orphans </dev/null
    fi

    bash "${SCRIPT_DIR}/sync_keycloak_redirect.sh" \
      "${PROJECT}" "docker-compose.yml,docker-compose.preview.yml" "secretshare" "keycloak" \
      "https://${PR_HOSTNAME}/api/auth/callback/keycloak"

    echo "=== Waiting for Tailscale container to authenticate ==="
    PR_IP=""
    for i in $(seq 1 20); do
      STATUS=$(docker compose "${COMPOSE_ARGS[@]}" exec -T </dev/null tailscale tailscale status --json 2>/dev/null | jq -r '.BackendState // empty' 2>/dev/null || true)
      if [ "$STATUS" = "Running" ]; then
        PR_IP=$(docker compose "${COMPOSE_ARGS[@]}" exec -T </dev/null tailscale tailscale ip -4 2>/dev/null | head -n1 | tr -d '\r\n' || true)
        echo "-> Tailscale node is Running with IP: ${PR_IP}"
        break
      fi
      echo "Waiting for Tailscale authentication... attempt $i/20 (status: ${STATUS:-connecting})"
      sleep 2
    done

    echo "=== Activating Tailscale Serve on port 443 (HTTPS) & 80 (HTTP) ==="
    docker compose "${COMPOSE_ARGS[@]}" exec -T </dev/null tailscale tailscale serve --bg --https=443 / http://web:3000 || true
    docker compose "${COMPOSE_ARGS[@]}" exec -T </dev/null tailscale tailscale serve --bg --http=80 http://web:3000 || true
    docker compose "${COMPOSE_ARGS[@]}" exec -T </dev/null tailscale tailscale serve status || true

    if [ -n "${PR_IP}" ]; then
      sed -i "/ ${PR_HOSTNAME}$/d" /etc/hosts || true
      echo "${PR_IP} ${PR_HOSTNAME}" >> /etc/hosts
      echo "-> Added ${PR_IP} ${PR_HOSTNAME} to /etc/hosts for local runner resolution"
    fi
    ;;

  down)
    REPO_DIR="${2:?repo_dir required}"
    PR_NUM="${3:?pr_num required}"
    PROJECT="pr-${PR_NUM}"
    WORKTREE_DIR="${REPO_DIR}/worktrees/${PROJECT}"

    echo "=== Tearing down PR ${PR_NUM} stack and volumes ==="
    sed -i "/ pr-${PR_NUM}\./d" /etc/hosts || true
    if [ -d "${WORKTREE_DIR}" ]; then
      PR_NUMBER="${PR_NUM}" docker compose -p "${PROJECT}" -f "${WORKTREE_DIR}/docker-compose.yml" -f "${WORKTREE_DIR}/docker-compose.preview.yml" down -v --remove-orphans </dev/null || true
      cd "${REPO_DIR}"
      git worktree remove --force "${WORKTREE_DIR}" || true
      git branch -D "${PROJECT}" || true
    else
      docker compose -p "${PROJECT}" down -v </dev/null || true
    fi
    ;;

  *)
    echo "Usage: $0 {up|down} ..." >&2
    exit 1
    ;;
esac
