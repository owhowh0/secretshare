#!/usr/bin/env python3
"""Pick free TCP ports or update conflicting inactive service ports in .env."""
import os
import re
import socket
import subprocess
import sys


def can_bind(port: int) -> bool:
    sock = socket.socket()
    try:
        sock.bind(("", port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def pick(preferred: int) -> int:
    for candidate in (preferred, 0):
        sock = socket.socket()
        try:
            sock.bind(("", candidate))
            return sock.getsockname()[1]
        except OSError:
            continue
        finally:
            sock.close()
    raise RuntimeError(f"Could not bind fallback port for {preferred}")


def service_running(project: str, service: str) -> bool:
    res = subprocess.run(
        [
            "docker",
            "ps",
            "-q",
            "-f",
            f"label=com.docker.compose.project={project}",
            "-f",
            f"label=com.docker.compose.service={service}",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return bool(res.stdout.strip())


def ensure_env_ports(env_path: str, project: str) -> None:
    with open(env_path, encoding="utf-8") as fh:
        content = fh.read()

    targets = [
        ("TRAEFIK_WEB_PORT", "traefik", 8081),
        ("TRAEFIK_DASHBOARD_PORT", "traefik", 8082),
        ("POSTGRES_PORT", "db", 5433),
        ("REDIS_PORT", "redis", 6380),
    ]

    for key, svc, preferred in targets:
        if service_running(project, svc):
            continue
        match = re.search(rf"^{key}=(\d+)\s*$", content, flags=re.MULTILINE)
        current = int(match.group(1)) if match else None
        needs_new = current is None or (key == "TRAEFIK_WEB_PORT" and current == 80) or not can_bind(current)
        if not needs_new:
            continue
        chosen = pick(preferred)
        if match:
            content = re.sub(rf"^{key}=.*$", f"{key}={chosen}", content, flags=re.MULTILINE)
        else:
            content += f"\n{key}={chosen}\n"

    fd = os.open(env_path, os.O_WRONLY | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(content)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--env":
        ensure_env_ports(sys.argv[2], sys.argv[3])
    else:
        print(*[pick(int(arg)) for arg in sys.argv[1:]])
