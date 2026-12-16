"""Configuracion especifica del microservicio relocation."""

from functools import lru_cache

from shared.config import Settings


class RelocationSettings(Settings):
    """Ajustes de relocation cargados desde variables de entorno."""

    urbanmove_service_name: str = "relocation"
    relocation_table_name: str = "urbanmove-relocation-dev"
    processed_events_table_name: str = "urbanmove-processed-events-dev"


@lru_cache(maxsize=1)
def get_relocation_settings() -> RelocationSettings:
    """Devuelve una instancia cacheada de RelocationSettings."""
    return RelocationSettings()
