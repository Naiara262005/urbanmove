"""Configuracion por variables de entorno de lambda_maintenance_detector."""

from functools import lru_cache

from shared.config import Settings


class MaintenanceDetectorSettings(Settings):
    """Ajustes de la Lambda de deteccion de mantenimiento."""

    urbanmove_service_name: str = "lambda-maintenance-detector"
    maintenance_service_url: str = "http://maintenance:8000"
    processed_events_table_name: str = "urbanmove-processed-events-dev"
    low_battery_threshold: int = 20
    maintenance_max_uses_threshold: int = 25
    http_timeout_seconds: float = 5.0
    http_max_retries: int = 3
    http_backoff_seconds: float = 0.2


@lru_cache(maxsize=1)
def get_maintenance_detector_settings() -> MaintenanceDetectorSettings:
    """Devuelve una instancia cacheada de MaintenanceDetectorSettings."""
    return MaintenanceDetectorSettings()
