"""API and Uvicorn logging with a server-generated request ID."""

import logging
import time
from contextvars import ContextVar
from copy import copy
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "X-Request-ID"
_current_request_id: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        token = _current_request_id.set(request_id)

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            _current_request_id.reset(token)


class RequestLogFormatter(logging.Formatter):
    converter = time.gmtime

    def __init__(self) -> None:
        super().__init__(
            "%(asctime)s.%(msecs)03dZ %(levelname)s %(name)s request_id=%(request_id)s %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )

    def format(self, record: logging.LogRecord) -> str:
        record = copy(record)
        record.request_id = getattr(record, "request_id", _current_request_id.get())
        if record.exc_info:
            # Uvicorn also logs ASGI exceptions. Keep the type without exposing
            # the exception text or chained database errors a second time.
            exception_type = type(record.exc_info[1]).__name__
            record.msg = f"{record.getMessage().rstrip()} exception={exception_type}"
            record.args = ()
        record.exc_info = record.exc_text = record.stack_info = None
        return super().format(record).replace("\r", r"\r").replace("\n", r"\n")


def build_logging_config(level: str) -> dict:
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"request": {"()": RequestLogFormatter}},
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "request",
                "stream": "ext://sys.stderr",
            },
        },
        "loggers": {
            name: {"handlers": ["console"], "level": level, "propagate": False}
            for name in ("secretshare", "uvicorn", "uvicorn.access")
        },
    }
