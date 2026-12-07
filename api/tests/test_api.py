import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.core.config import Settings
from app.main import app, create_app
from httpx import ASGITransport, AsyncClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import SQLAlchemyError

from tests.conftest import make_token


# ---------------------------------------------------------------------------
# Unauthenticated endpoints
# ---------------------------------------------------------------------------
class TestHealthEndpoints:
    @pytest.fixture
    def readiness_dependencies(self, monkeypatch):
        redis = AsyncMock()
        redis.ping.return_value = True
        engine = MagicMock()
        connection = engine.connect.return_value.__aenter__.return_value
        connection.execute = AsyncMock()
        monkeypatch.setattr(app.state, "redis", redis, raising=False)
        monkeypatch.setattr(app.state, "db_engine", engine, raising=False)
        return redis.ping, connection.execute

    async def test_health_returns_ok(self, client):
        r = await client.get("/health")
        assert r.status_code == 200
        assert r.json() == {"status": "ok"}

    async def test_readiness_checks_both_dependencies(self, client, readiness_dependencies):
        ping, execute = readiness_dependencies

        response = await client.get("/health/ready")

        assert response.status_code == 200
        assert response.json() == {
            "status": "ready",
            "dependencies": {"redis": "ok", "postgres": "ok"},
        }
        ping.assert_awaited_once_with()
        execute.assert_awaited_once()
        assert str(execute.await_args.args[0]) == "SELECT 1"

    @pytest.mark.parametrize(
        ("redis_down", "postgres_down"), [(True, False), (False, True), (True, True)]
    )
    async def test_dependency_failure_affects_readiness_only(
        self, client, readiness_dependencies, redis_down, postgres_down
    ):
        ping, execute = readiness_dependencies
        if redis_down:
            ping.side_effect = RedisConnectionError("Redis connection failed")
        if postgres_down:
            execute.side_effect = SQLAlchemyError("PostgreSQL query failed")

        liveness = await client.get("/health")
        assert liveness.status_code == 200
        assert liveness.json() == {"status": "ok"}
        ping.assert_not_awaited()
        execute.assert_not_awaited()

        readiness = await client.get("/health/ready")
        assert readiness.status_code == 503
        assert readiness.json() == {
            "status": "not_ready",
            "dependencies": {
                "redis": "unavailable" if redis_down else "ok",
                "postgres": "unavailable" if postgres_down else "ok",
            },
        }

    async def test_readiness_without_postgres(self, client, readiness_dependencies, monkeypatch):
        monkeypatch.setattr(app.state, "db_engine", None)

        response = await client.get("/health/ready")

        assert response.status_code == 503
        assert response.json()["dependencies"] == {"redis": "ok", "postgres": "unavailable"}

    @pytest.mark.parametrize("dependency", ["redis", "postgres"])
    async def test_readiness_times_out_a_hung_dependency(
        self, client, readiness_dependencies, dependency, monkeypatch
    ):
        ping, execute = readiness_dependencies
        checks = {"redis": ping, "postgres": execute}

        async def hang(*_args):
            await asyncio.Event().wait()

        checks[dependency].side_effect = hang
        monkeypatch.setattr("app.main.READINESS_TIMEOUT_SECONDS", 0.05)

        response = await asyncio.wait_for(client.get("/health/ready"), timeout=3)

        assert response.status_code == 503
        expected = {"redis": "ok", "postgres": "ok"}
        expected[dependency] = "unavailable"
        assert response.json()["dependencies"] == expected

    async def test_root_returns_welcome(self, client):
        r = await client.get("/")
        assert r.status_code == 200
        assert "message" in r.json()


# ---------------------------------------------------------------------------
# /me — OAuth protected
# ---------------------------------------------------------------------------
class TestMeEndpoint:
    async def test_valid_token_returns_claims(self, client, private_key_pem):
        token = make_token(private_key_pem)
        r = await client.get("/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        data = r.json()
        assert data["sub"] == "user-123"
        assert data["email"] == "test@example.com"
        assert data["preferred_username"] == "testuser"

    async def test_no_token_returns_401(self, client):
        r = await client.get("/me")
        assert r.status_code == 401
        assert r.headers.get("WWW-Authenticate") == "Bearer"

    async def test_expired_token_returns_401(self, client, private_key_pem):
        token = make_token(private_key_pem, exp_delta=-60)
        r = await client.get("/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401
        assert r.json()["detail"] == "Invalid or expired token"

    async def test_wrong_audience_returns_401(self, client, private_key_pem):
        token = make_token(private_key_pem, audience="some-other-service")
        r = await client.get("/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401

    async def test_wrong_issuer_returns_401(self, client, private_key_pem):
        token = make_token(private_key_pem, iss="http://evil.example.com/realms/fake")
        r = await client.get("/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401
        assert r.json()["detail"] == "Invalid or expired token"

    async def test_issuer_with_default_port_is_accepted(self, client, private_key_pem):
        from tests.conftest import TEST_REALM

        token = make_token(
            private_key_pem,
            iss=f"http://keycloak:80/realms/{TEST_REALM}",
        )
        # TEST_KEYCLOAK_URL in conftest is http://keycloak:8080; override issuer to :80 equivalent
        from app.core.config import Settings, get_settings
        from app.main import app
        from tests.conftest import TEST_CLIENT_ID, TEST_KEYCLOAK_URL

        previous = app.dependency_overrides.get(get_settings)
        app.dependency_overrides[get_settings] = lambda: Settings(
            _env_file=None,
            environment="testing",
            keycloak_url=TEST_KEYCLOAK_URL,
            keycloak_realm=TEST_REALM,
            keycloak_client_id=TEST_CLIENT_ID,
            keycloak_issuer=f"http://keycloak/realms/{TEST_REALM}",
        )
        try:
            r = await client.get("/me", headers={"Authorization": f"Bearer {token}"})
            assert r.status_code == 200
        finally:
            if previous is not None:
                app.dependency_overrides[get_settings] = previous
            else:
                app.dependency_overrides.pop(get_settings, None)

    async def test_unknown_kid_returns_401(self, client, private_key_pem):
        # Token is signed with our key but claims a kid that isn't in the JWKS
        token = make_token(private_key_pem, kid="unknown-kid-xyz")
        r = await client.get("/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401
        # The unknown kid must not be distinguishable from any other rejection.
        assert r.json()["detail"] == "Invalid or expired token"

    async def test_garbage_token_returns_401(self, client):
        r = await client.get("/me", headers={"Authorization": "Bearer not.a.jwt"})
        assert r.status_code == 401

    async def test_keycloak_unreachable_returns_503(
        self, client_no_keycloak, private_key_pem
    ):
        token = make_token(private_key_pem)
        r = await client_no_keycloak.get(
            "/me", headers={"Authorization": f"Bearer {token}"}
        )
        assert r.status_code == 503
        assert "unavailable" in r.json()["detail"]


# ---------------------------------------------------------------------------
# Global Exception Handling
# ---------------------------------------------------------------------------
class TestErrorHandling:
    async def test_unhandled_exception_returns_500_without_leaking_traceback(self, caplog):
        from app.api.routes.secrets import get_secret_service
        from app.core.auth import get_current_user
        from tests.fakes import recipient_claims

        def _crashing_service():
            raise RuntimeError("Database password leaked in raw traceback :(")

        app.dependency_overrides[get_secret_service] = _crashing_service
        # Reveal requires a signed-in user; without one the request would stop
        # at the 401 and never reach the crashing service.
        app.dependency_overrides[get_current_user] = recipient_claims

        try:
            transport = ASGITransport(app=app, raise_app_exceptions=False)
            async with AsyncClient(transport=transport, base_url="http://test") as ac:
                r = await ac.post("/secrets/reveal", json={"payload_id": "any-id"})

                assert r.status_code == 500
                assert r.json() == {"detail": "Internal server error"}
                assert "password leaked" not in r.text
                assert "password leaked" not in caplog.text
                error = next(item for item in caplog.records if item.name == "secretshare.api")
                assert "RuntimeError" in error.getMessage()
                assert error.request_id == r.headers["X-Request-ID"]
        finally:
            app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# CORS
# ---------------------------------------------------------------------------
class TestCORS:
    async def test_cors_headers_present_for_allowed_origin(self, client):
        origin = "http://localhost:3000"
        r = await client.get("/health", headers={"Origin": origin})

        assert r.status_code == 200
        assert r.headers.get("access-control-allow-origin") == origin
        assert r.headers.get("access-control-allow-credentials") == "true"

    async def test_cors_preflight_options(self, client):
        origin = "http://localhost:3000"
        r = await client.options(
            "/secrets",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

        assert r.status_code == 200
        assert r.headers.get("access-control-allow-origin") == origin
        assert "POST" in r.headers.get("access-control-allow-methods", "")


# ---------------------------------------------------------------------------
# Security Headers & Docs CSP
# ---------------------------------------------------------------------------
class TestSecurityHeaders:
    async def test_normal_route_has_strict_csp(self, client):
        r = await client.get("/health")
        assert r.status_code == 200
        assert r.headers.get("content-security-policy") == "default-src 'none'; frame-ancestors 'none'"

    async def test_docs_csp_not_applied_to_other_paths(self, client):
        r = await client.get("/secrets/docs")
        assert r.headers.get("content-security-policy") == "default-src 'none'; frame-ancestors 'none'"

    async def test_docs_route_allows_swagger_ui_assets(self, client):
        r = await client.get("/docs")
        assert r.status_code == 200
        csp = r.headers.get("content-security-policy", "")
        assert "https://cdn.jsdelivr.net" in csp
        assert "'unsafe-inline'" in csp
        assert "frame-ancestors 'none'" in csp

    async def test_production_disables_docs_and_openapi(self):
        prod_settings = Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+asyncpg://u:p@db:5432/db",
            keycloak_url="http://keycloak:8080/keycloak",
            keycloak_realm="secretshare",
            keycloak_client_id="secretshare-api",
            keycloak_issuer="http://localhost/keycloak/realms/secretshare",
        )
        prod_app = create_app(prod_settings)
        async with AsyncClient(
            transport=ASGITransport(app=prod_app), base_url="http://test"
        ) as ac:
            for path in ("/docs", "/redoc", "/openapi.json"):
                r = await ac.get(path)
                assert r.status_code == 404, f"{path} returned {r.status_code} in production"
