"""Configuracion especifica del microservicio maintenance."""

from functools import lru_cache

from shared.config import Settings


class MaintenanceSettings(Settings):
    """Ajustes de maintenance cargados desde variables de entorno."""

    urbanmove_service_name: str = "maintenance"
    maintenance_table_name: str = "urbanmove-maintenance-dev"


@lru_cache(maxsize=1)
def get_maintenance_settings() -> MaintenanceSettings:
    """Devuelve una instancia cacheada de MaintenanceSettings."""
    return MaintenanceSettings()
