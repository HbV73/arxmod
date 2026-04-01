"""ASGI entry: ``uvicorn api_server:app`` or ``python -m api_server``."""

from kernel.app import create_app

app = create_app()

__all__ = ["app"]
