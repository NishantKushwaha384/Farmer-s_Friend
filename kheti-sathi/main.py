"""Single FastAPI entry point for Kheti Sathi."""

from __future__ import annotations

import os
import socket

import uvicorn

from kheti_sathi.web.app import app


__all__ = ["app"]


def _is_port_in_use(port: int) -> bool:
    """Return whether a local process is already listening on the requested port."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8002"))
    if _is_port_in_use(port):
        print(
            f"Port {port} is already in use. Reuse the existing server or stop "
            "the process using that port before starting Kheti Sathi again."
        )
        raise SystemExit(0)
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=os.getenv("UVICORN_RELOAD", "true").lower() == "true",
    )
