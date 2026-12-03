"""Log filters that keep capability-bearing identifiers out of log files.

Reveal and existence requests carry the payload id in the body. The filter also
scrubs id-bearing paths from access and diagnostic logs and removes access-log
query strings.
"""

import logging
import re

# Any /secrets/ path segment that is not one of the known, id-free routes.
# `token_urlsafe(32)` yields 43 base64url characters, but the pattern is kept
# broad on purpose: anything id-shaped in that position is redacted.
_SECRET_PATH = re.compile(
    r"(/secrets/)(?!(?:reveal|exists)(?=[^A-Za-z0-9_-]|$))[A-Za-z0-9_-]+"
)

REDACTED = r"\1<redacted>"


class RedactSecretPaths(logging.Filter):
    """Rewrites secret ids out of a record before any handler formats it."""

    def filter(self, record: logging.LogRecord) -> bool:
        if (
            record.name == "uvicorn.access"
            and isinstance(record.args, tuple)
            and len(record.args) == 5
            and isinstance(record.args[2], str)
        ):
            client, method, target, version, status = record.args
            record.args = (client, method, target.partition("?")[0], version, status)
        if isinstance(record.msg, str):
            record.msg = _SECRET_PATH.sub(REDACTED, record.msg)

        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    key: self._scrub(value) for key, value in record.args.items()
                }
            else:
                record.args = tuple(self._scrub(value) for value in record.args)

        return True

    @staticmethod
    def _scrub(value: object) -> object:
        if isinstance(value, str):
            return _SECRET_PATH.sub(REDACTED, value)
        return value


def install_secret_path_redaction() -> None:
    """Attaches the filter to the loggers that can print a request path."""
    for name in ("uvicorn.access", "uvicorn.error", "secretshare.api"):
        logger = logging.getLogger(name)
        if not any(isinstance(f, RedactSecretPaths) for f in logger.filters):
            logger.addFilter(RedactSecretPaths())
