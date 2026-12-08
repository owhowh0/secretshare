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
        """Ensures Compose files are clean, traefik-free, and route previews via Tailscale to web."""
        assert DOCKER_COMPOSE_PREVIEW.is_file()

        class _ComposeLoader(yaml.SafeLoader):
            pass

        for tag in ("!reset", "!override"):
            _ComposeLoader.add_constructor(
                tag,
                lambda loader, node: (
                    loader.construct_sequence(node)
                    if isinstance(node, yaml.SequenceNode)
                    else loader.construct_mapping(node)
                    if isinstance(node, yaml.MappingNode)
                    else loader.construct_scalar(node)
                ),
            )

        base_raw = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        preview_raw = DOCKER_COMPOSE_PREVIEW.read_text(encoding="utf-8")
        dev_raw = (REPO_ROOT / "docker-compose.dev.yml").read_text(encoding="utf-8")
        assert "traefik" not in base_raw.lower()
        assert "traefik" not in preview_raw.lower()

        base = yaml.load(base_raw, Loader=_ComposeLoader)
        preview = yaml.load(preview_raw, Loader=_ComposeLoader)
        dev = yaml.load(dev_raw, Loader=_ComposeLoader)

        # Base compose: plain 3000:3000 on web, no DB/Redis host ports, no keycloak-db-init, no explicit networks
        base_svcs = base["services"]
        assert base_svcs["web"]["ports"] == ["3000:3000"]
        assert "ports" not in base_svcs["db"]
        assert "ports" not in base_svcs["redis"]
        assert "keycloak-db-init" not in base_svcs
        for svc in base_svcs.values():
            assert "networks" not in svc
        assert "./keycloak/keycloak.conf:/opt/keycloak/conf/keycloak.conf:ro" in base_svcs["keycloak"].get("volumes", [])
        for key in ("REDIS_URL", "TLS_CA_CERT", "KEYCLOAK_URL", "KEYCLOAK_REALM", "KEYCLOAK_CLIENT_ID"):
            assert key not in base_svcs["api"].get("environment", {})
        assert "INTERNAL_KEYCLOAK_URL" not in base_svcs["web"].get("environment", {})
        assert "AUTH_KEYCLOAK_ISSUER" not in base_svcs["web"].get("environment", {})
        assert "NEXT_PUBLIC_BASE_PATH" not in base_svcs["web"].get("environment", {})

        # Keycloak conf carries static & DB defaults
        kc_conf = (REPO_ROOT / "keycloak" / "keycloak.conf").read_text(encoding="utf-8")
        for line in (
            "db-url-host=db",
            "db-url-database=keycloak",
            "db-url-properties=?ssl=true&sslmode=require",
            "db-username=secretshare",
        ):
            assert line in kc_conf

        # Dev compose exposes DB/Redis locally
        assert dev["services"]["db"]["ports"] == ["127.0.0.1:5432:5432"]
        assert dev["services"]["redis"]["ports"] == ["127.0.0.1:6379:6379"]

        # Preview overlay resets web ports, runs dev mode, and adds tailscale
        prev_svcs = preview["services"]
        assert prev_svcs["web"].get("ports") == []
        assert "${PR_HOSTNAME" in prev_svcs["web"]["environment"]["AUTH_URL"]
        assert "${PR_HOSTNAME" in prev_svcs["web"]["environment"]["KEYCLOAK_ISSUER"]
        assert prev_svcs["api"]["environment"]["ENVIRONMENT"] == "development"
        assert prev_svcs["keycloak"]["command"] == "start-dev --import-realm"
        assert "tailscale" in prev_svcs
        assert prev_svcs["tailscale"].get("hostname") == "pr-${PR_NUMBER:-1}"
        assert "./tailscale/serve.json:/config/serve.json:ro" in prev_svcs["tailscale"].get("volumes", [])

        assert "INTERNAL_API_URL || 'http://api:8000'" in NEXT_CONFIG.read_text(encoding="utf-8")
        assert 'INTERNAL_KEYCLOAK_URL="http://keycloak:8080"' in (WEB_DIR / "Dockerfile").read_text(encoding="utf-8")
        api_dockerfile = (REPO_ROOT / "api" / "Dockerfile").read_text(encoding="utf-8")
        for default_env in (
            'REDIS_URL="rediss://redis:6379/0"',
            'TLS_CA_CERT="/certs/ca.crt"',
            'KEYCLOAK_URL="http://keycloak:8080/keycloak"',
        ):
            assert default_env in api_dockerfile

        serve_cfg = (REPO_ROOT / "tailscale" / "serve.json").read_text(encoding="utf-8")
        assert "http://web:3000" in serve_cfg
        assert "traefik" not in serve_cfg
