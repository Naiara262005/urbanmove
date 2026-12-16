"""Capa API FastAPI del microservicio relocation."""

from services.relocation.api.main import app, create_app

__all__ = ["app", "create_app"]
