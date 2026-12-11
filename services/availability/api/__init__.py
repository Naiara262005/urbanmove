"""Capa API FastAPI del microservicio availability."""

from services.availability.api.main import app, create_app

__all__ = ["app", "create_app"]
