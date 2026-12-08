#!/usr/bin/env python3
"""Pick free TCP ports or update conflicting inactive service ports in .env."""
import os
import re
import socket
import subprocess
import sys


def can_bind(port: int) -> bool:
    for family, addr in ((socket.AF_INET, ""), (socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::")):
        sock = socket.socket(family, socket.SOCK_STREAM)
        try:
            if family == socket.AF_INET6 and hasattr(socket, "IPV6_V6ONLY"):
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            sock.bind((addr, port))
        except OSError as exc:
            # Ignore IPv6 unavailable on IPv4-only kernels
            if family == socket.AF_INET6 and exc.errno in (97, 99):
                continue
            return False
        finally:
            sock.close()
    return True


def pick(preferred: int) -> int:
    if can_bind(preferred):
        return preferred
    for _ in range(20):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(("", 0))
            port = sock.getsockname()[1]
        finally:
            sock.close()
        if can_bind(port):
            return port
    raise RuntimeError(f"Could not find free IPv4/IPv6 port for {preferred}")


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

    if re.search(r"^TRAEFIK_WEB_PORT=", content, flags=re.MULTILINE) and not re.search(
        r"^WEB_PORT=", content, flags=re.MULTILINE
    ):
        content = re.sub(r"^TRAEFIK_WEB_PORT=", "WEB_PORT=", content, flags=re.MULTILINE)

    targets = [
        ("WEB_PORT", "web", 8081),
        ("KEYCLOAK_HOST_PORT", "keycloak", 8082),
        ("POSTGRES_PORT", "db", 5433),
        ("REDIS_PORT", "redis", 6380),
    ]

    for key, svc, preferred in targets:
        if service_running(project, svc):
            continue
        match = re.search(rf"^{key}=(\d+)\s*$", content, flags=re.MULTILINE)
        current = int(match.group(1)) if match else None
        needs_new = current is None or (key == "WEB_PORT" and current == 80) or not can_bind(current)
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
