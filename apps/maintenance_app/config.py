"""Configuracion por variables de entorno de la App de Mantenimiento."""

from functools import lru_cache

from shared.config import Settings


class MaintenanceAppSettings(Settings):
    """URLs de los 4 microservicios consumidos por la App de Mantenimiento."""

    urbanmove_service_name: str = "maintenance-app"
    inventory_service_url: str = "http://inventory:8000"
    availability_service_url: str = "http://availability:8000"
    maintenance_service_url: str = "http://maintenance:8000"
    relocation_service_url: str = "http://relocation:8000"
    http_timeout_seconds: float = 5.0


@lru_cache(maxsize=1)
def get_maintenance_app_settings() -> MaintenanceAppSettings:
    """Devuelve una instancia cacheada de MaintenanceAppSettings."""
    return MaintenanceAppSettings()
