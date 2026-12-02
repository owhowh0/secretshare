#!/usr/bin/env python3
"""Ensure an exact HTTPS redirect URI and web origin exist for secretshare-api."""
import json
import sys


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(f"Usage: {sys.argv[0]} <realm-export.json> <domain>")

    path, domain = sys.argv[1], sys.argv[2]
    with open(path, encoding="utf-8") as fh:
        realm = json.load(fh)

    callback = f"https://{domain}/api/auth/callback/keycloak"
    origin = f"https://{domain}"
    for client in realm.get("clients", []):
        if client.get("clientId") == "secretshare-api":
            redirects = client.setdefault("redirectUris", [])
            if callback not in redirects:
                redirects.append(callback)
            origins = client.setdefault("webOrigins", [])
            if origin not in origins:
                origins.append(origin)

    with open(path, "w", encoding="utf-8") as fh:
        json.dump(realm, fh, indent=2)


if __name__ == "__main__":
    main()
