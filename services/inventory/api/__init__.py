"""Capa API FastAPI del microservicio inventory."""

from services.inventory.api.main import app, create_app

__all__ = ["app", "create_app"]
