import asyncio
import logging
from contextlib import asynccontextmanager

from app.api.errors import register_exception_handlers
from app.api.routes.keys import router as keys_router
from app.api.routes.secrets import router as secrets_router
from app.core.auth import get_current_user
from app.core.config import Settings, get_settings
from app.core.headers import SecurityHeadersMiddleware
from app.core.limits import BODY_OVERHEAD_BYTES, BodySizeLimitMiddleware
from app.core.logging_config import REQUEST_ID_HEADER, RequestIdMiddleware
from app.core.logging_filters import install_secret_path_redaction
from app.core.proxy import TrustedProxyMiddleware
from app.db.session import create_engine, create_session_factory, dispose_engine
from app.storage.redis_store import create_redis_client
from asyncpg import PostgresError
from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.responses import JSONResponse
from starlette.types import ASGIApp

logger = logging.getLogger("secretshare.api")

# Keep each check below the deployment probe's five-second HTTP timeout.
READINESS_TIMEOUT_SECONDS = 3.0

# Installed at import time so no request can be logged before it is in place.
install_secret_path_redaction()

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Some launchers configure logging after importing the app.
    install_secret_path_redaction()

    settings = get_settings()

    redis = create_redis_client(
        settings.redis_url,
        tls_ca_cert=settings.tls_ca_cert,
        connect_timeout=settings.redis_connect_timeout_seconds,
        socket_timeout=settings.redis_socket_timeout_seconds,
    )
    app.state.redis = redis

    engine = (
        create_engine(
            settings.database_url,
            tls_ca_cert=settings.tls_ca_cert,
            connect_timeout=settings.db_connect_timeout_seconds,
            command_timeout=settings.db_command_timeout_seconds,
            pool_timeout=settings.db_pool_timeout_seconds,
        )
        if settings.database_url
        else None
    )
    app.state.db_engine = engine
    app.state.db_session_factory = create_session_factory(engine) if engine else None

    if engine is None:
        logger.warning("DATABASE_URL is not set — audit logging is disabled.")

    try:
        yield
    finally:
        await redis.aclose()
        app.state.redis = None
        if engine is not None:
            await dispose_engine(engine)
        app.state.db_engine = None
        app.state.db_session_factory = None


class SecretShareAPI(FastAPI):
    def build_middleware_stack(self) -> ASGIApp:
        # Include the responses Starlette produces for unhandled exceptions.
        return RequestIdMiddleware(super().build_middleware_stack())


async def _redis_is_ready(redis: Redis | None) -> bool:
    if redis is None:
        return False
    try:
        async with asyncio.timeout(READINESS_TIMEOUT_SECONDS):
            return bool(await redis.ping())
    except (RedisError, OSError):
        return False


async def _postgres_is_ready(engine: AsyncEngine | None) -> bool:
    if engine is None:
        return False
    try:
        async with asyncio.timeout(READINESS_TIMEOUT_SECONDS):
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, PostgresError, OSError):
        return False
    return True


def create_app(app_settings: Settings | None = None) -> SecretShareAPI:
    """Build the FastAPI application, disabling Swagger UI and OpenAPI schema in production."""
    cfg = app_settings or get_settings()
    # Swagger UI loads scripts from a CDN without SRI and needs 'unsafe-inline'
    # (ZAP alerts 10055, 90003, 10017); production serves neither UI nor schema.
    docs_enabled = cfg.environment != "production"

    application = SecretShareAPI(
        title="SecretShare API",
        version="0.1.0",
        root_path=cfg.root_path,
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )

    # CORS
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER],
    )

    # Middleware runs in reverse registration order, so the body size limit is
    # added last to make it the outermost layer: an oversized request is rejected
    # before any other middleware or route buffers it.
    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(
        BodySizeLimitMiddleware,
        max_body_bytes=cfg.max_payload_bytes + BODY_OVERHEAD_BYTES,
    )
    # Resolve the client address before the rate limiter, audit, and CORS run.
    application.add_middleware(TrustedProxyMiddleware, trusted_proxies=cfg.trusted_proxies)

    # Include routers
    application.include_router(secrets_router)
    application.include_router(keys_router)
    register_exception_handlers(application)

    @application.get("/health", tags=["Health"])
    async def health_check():
        return {"status": "ok"}

    @application.get(
        "/health/ready",
        tags=["Health"],
        responses={503: {"description": "Redis or PostgreSQL is unavailable"}},
    )
    async def readiness_check(request: Request) -> JSONResponse:
        state = request.app.state
        redis_ready, postgres_ready = await asyncio.gather(
            _redis_is_ready(getattr(state, "redis", None)),
            _postgres_is_ready(getattr(state, "db_engine", None)),
        )
        ready = redis_ready and postgres_ready
        return JSONResponse(
            status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
            headers={"Cache-Control": "no-store"},
            content={
                "status": "ready" if ready else "not_ready",
                "dependencies": {
                    "redis": "ok" if redis_ready else "unavailable",
                    "postgres": "ok" if postgres_ready else "unavailable",
                },
            },
        )

    @application.get("/", tags=["Root"])
    async def root():
        return {"message": "Welcome to SecretShare API"}

    @application.get("/me", tags=["Auth"])
    async def me(claims: dict = Depends(get_current_user)):
        """
        Returns the decoded Keycloak token claims for the current user.
        Use this to verify OAuth is wired up correctly.
        """
        return claims

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "-")
        route = request.scope.get("route")
        logger.error(
            "Unhandled error processing %s %s (%s)",
            request.method,
            getattr(route, "path", "<unmatched route>"),
            type(exc).__name__,
            extra={"request_id": request_id},
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
        )

    return application


app = create_app(settings)
