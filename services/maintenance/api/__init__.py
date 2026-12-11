"""Capa API FastAPI del microservicio maintenance."""

from services.maintenance.api.main import app, create_app

__all__ = ["app", "create_app"]
