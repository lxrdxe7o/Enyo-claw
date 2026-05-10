from __future__ import annotations

import uvicorn

from app.config import get_settings


def main() -> None:
    s = get_settings()
    uvicorn.run(
        "app.webhook:app",
        host=s.webhook_host,
        port=s.webhook_port,
        log_level="info",
    )


if __name__ == "__main__":
    main()
