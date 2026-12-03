import uvicorn

from app.core.config import get_settings
from app.core.logging_config import build_logging_config


def main() -> None:
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        proxy_headers=False,
        server_header=False,
        log_config=build_logging_config(get_settings().log_level),
    )


if __name__ == "__main__":
    main()
