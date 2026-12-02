#!/usr/bin/env python3
"""Print free TCP ports for each preferred port passed on argv."""
import socket
import sys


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


if __name__ == "__main__":
    ports = [pick(int(arg)) for arg in sys.argv[1:]]
    print(*ports)
