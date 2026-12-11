"""Configuracion especifica del microservicio availability."""

from functools import lru_cache

from shared.config import Settings


class AvailabilitySettings(Settings):
    """Ajustes de availability cargados desde variables de entorno."""

    urbanmove_service_name: str = "availability"
    availability_table_name: str = "urbanmove-availability-dev"
    processed_events_table_name: str = "urbanmove-processed-events-dev"
    low_battery_threshold: int = 20


@lru_cache(maxsize=1)
def get_availability_settings() -> AvailabilitySettings:
    """Devuelve una instancia cacheada de AvailabilitySettings."""
    return AvailabilitySettings()
