import re
from pathlib import Path
from urllib.parse import urljoin
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
WEB_DIR = REPO_ROOT / "web"
APP_PAGE = WEB_DIR / "app" / "page.tsx"
AUTH_TS = WEB_DIR / "auth.ts"
AUTH_ROUTE = WEB_DIR / "app" / "api" / "auth" / "[...nextauth]" / "route.ts"
PKCE_TS = WEB_DIR / "lib" / "pkce.ts"
LEGACY_AUTH_TS = WEB_DIR / "lib" / "auth.ts"
NEXT_CONFIG = WEB_DIR / "next.config.ts"
DOCKER_COMPOSE_PREVIEW = REPO_ROOT / "docker-compose.preview.yml"


class TestFrontendAssets:
    """Validates frontend Next.js files and UI contracts."""

    def test_app_page_exists_and_contains_required_elements(self):
        assert APP_PAGE.is_file(), f"Missing {APP_PAGE}"
        content = APP_PAGE.read_text(encoding="utf-8")

        required_snippets = [
            "<h1>SecretShare</h1>",
            'id="auth-section"',
            'id="login-btn"',
            'id="logout-btn"',
            'id="create-btn"',
            'id="retrieve-btn"',
        ]
        for snippet in required_snippets:
            assert snippet in content, f"Expected {snippet} in web/app/page.tsx"

    def test_next_config_enables_standalone_and_trailing_slash(self):
        assert NEXT_CONFIG.is_file(), f"Missing {NEXT_CONFIG}"
        content = NEXT_CONFIG.read_text(encoding="utf-8")
        assert "output: 'standalone'" in content
        assert "basePath: process.env.NEXT_PUBLIC_BASE_PATH ?? ''" in content
        assert "trailingSlash: true" in content

    def test_auth_js_module_configured_with_keycloak(self):
        assert AUTH_TS.is_file(), f"Missing {AUTH_TS}"
        content = AUTH_TS.read_text(encoding="utf-8")
        assert "NextAuth" in content
        assert "Keycloak" in content
        assert "secretshare-api" in content
        assert "callbacks" in content
        assert "accessToken" in content

    def test_auth_route_handler_exists(self):
        assert AUTH_ROUTE.is_file(), f"Missing {AUTH_ROUTE}"
        content = AUTH_ROUTE.read_text(encoding="utf-8")
        assert "handlers" in content
        assert "GET" in content and "POST" in content

    def test_legacy_pkce_modules_deleted(self):
        assert not PKCE_TS.exists(), "Legacy web/lib/pkce.ts should be removed after Auth.js migration"
        assert not LEGACY_AUTH_TS.exists(), "Legacy web/lib/auth.ts should be removed after Auth.js migration"


class TestPreviewSubpathResolutionEdgeCases:
    """Tests subpath RFC 3986 relative URL resolution and redirect protections."""

    def test_rfc3986_relative_resolution_edge_case(self):
        """Documents why hitting /pr-9 without trailing slash causes /app.js 404."""
        # When user navigates to /pr-9 (no trailing slash):
        naive_resolution = urljoin("http://staging-server/pr-9", "app.js")
        assert naive_resolution == "http://staging-server/app.js", (
            "RFC 3986 treats 'pr-9' as a file in '/', so 'app.js' resolves to root domain /app.js!"
        )

        # When redirected to /pr-9/ (with trailing slash):
        fixed_resolution = urljoin("http://staging-server/pr-9/", "app.js")
        assert fixed_resolution == "http://staging-server/pr-9/app.js"

    def test_js_dynamic_basepath_regex(self):
        """Verifies JS basePath regex logic across multiple URL formats."""
        pattern = re.compile(r"^(\/pr-\d+)")

        # Preview URL without trailing slash
        match = pattern.match("/pr-9")
        assert match is not None
        assert match.group(1) == "/pr-9"

        # Preview URL with trailing slash
        match = pattern.match("/pr-9/")
        assert match is not None
        assert match.group(1) == "/pr-9"

        # Preview URL with sub-resource
        match = pattern.match("/pr-42/api/health")
        assert match is not None
        assert match.group(1) == "/pr-42"

        # Local root URL
        match = pattern.match("/")
        assert match is None

    def test_docker_compose_preview_subdomain_routing(self):
        """Ensures docker-compose.preview.yml routes preview traffic via Tailscale directly to web."""
        assert DOCKER_COMPOSE_PREVIEW.is_file()
        content = DOCKER_COMPOSE_PREVIEW.read_text(encoding="utf-8")
        data = yaml.safe_load(content)
        services = data.get("services", {})

        assert "traefik-net" not in data.get("networks", {})
        assert "tailscale" in services, "docker-compose.preview.yml must define tailscale service"
        assert services["tailscale"].get("hostname") == "pr-${PR_NUMBER:-1}"
        assert "./tailscale/serve.json:/config/serve.json:ro" in services["tailscale"].get("volumes", [])

        web_env = services.get("web", {}).get("environment", {})
        if isinstance(web_env, list):
            web_env = dict(item.split("=", 1) for item in web_env)

        assert "${PR_HOSTNAME" in web_env.get("AUTH_URL", "")
        assert "${PR_HOSTNAME" in web_env.get("KEYCLOAK_ISSUER", "")
        assert "INTERNAL_API_URL || 'http://api:8000'" in NEXT_CONFIG.read_text(encoding="utf-8")
        web_dockerfile = (WEB_DIR / "Dockerfile").read_text(encoding="utf-8")
        assert 'INTERNAL_KEYCLOAK_URL="http://keycloak:8080"' in web_dockerfile

        api_dockerfile = (REPO_ROOT / "api" / "Dockerfile").read_text(encoding="utf-8")
        for default_env in (
            'REDIS_URL="rediss://redis:6379/0"',
            'TLS_CA_CERT="/certs/ca.crt"',
            'KEYCLOAK_URL="http://keycloak:8080/keycloak"',
        ):
            assert default_env in api_dockerfile

        for compose_file in (REPO_ROOT / "docker-compose.yml", DOCKER_COMPOSE_PREVIEW):
            raw_compose = compose_file.read_text(encoding="utf-8")
            assert "traefik" not in raw_compose.lower()
            compose_data = yaml.safe_load(raw_compose)
            svcs = compose_data["services"]
            assert "./keycloak/keycloak.conf:/opt/keycloak/conf/keycloak.conf:ro" in svcs["keycloak"].get("volumes", [])
            for svc_name in ("api", "keycloak-db-init"):
                assert "POSTGRES_PASSWORD" not in svcs[svc_name].get("environment", {})
            for key in ("REDIS_URL", "TLS_CA_CERT", "KEYCLOAK_URL", "KEYCLOAK_REALM", "KEYCLOAK_CLIENT_ID"):
                assert key not in svcs["api"].get("environment", {})
            assert "INTERNAL_KEYCLOAK_URL" not in svcs["web"].get("environment", {})
            assert "AUTH_KEYCLOAK_ISSUER" not in svcs["web"].get("environment", {})
            assert "NEXT_PUBLIC_BASE_PATH" not in svcs["web"].get("environment", {})

        serve_cfg = (REPO_ROOT / "tailscale" / "serve.json").read_text(encoding="utf-8")
        assert "http://web:3000" in serve_cfg
        assert "traefik" not in serve_cfg
